package server

import (
	"crypto/rand"
	"encoding/base64"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"log/slog"
	"mime"
	"net/http"
	"net/url"
	"regexp"
	"strconv"
	"strings"
	"time"
	"unicode"

	"zhishu-relay/internal/auth"
	"zhishu-relay/internal/config"
	"zhishu-relay/internal/store"
)

const (
	protocolVersion      = 1
	serviceName          = "zhishu-relay-go"
	maxAckIDs            = 100
	maxSnapshotCards     = 60
	maxSnapshotSchedules = 100
	maxAckBodyBytes      = 1 * 1024 * 1024
	maxSnapshotBodyBytes = 32 * 1024 * 1024
	multipartMemoryBytes = 4 * 1024 * 1024
)

type mimeSpec struct {
	ext  string
	mime string
}

var mimeToSpec = map[string]mimeSpec{
	"image/png":  {ext: "png", mime: "image/png"},
	"image/jpeg": {ext: "jpg", mime: "image/jpeg"},
	"image/jpg":  {ext: "jpg", mime: "image/jpeg"},
	"image/webp": {ext: "webp", mime: "image/webp"},
	"image/gif":  {ext: "gif", mime: "image/gif"},
}

var allowedKinds = map[string]struct{}{
	"link":     {},
	"text":     {},
	"image":    {},
	"notice":   {},
	"chat_log": {},
}

var (
	httpURLOnlyRe = regexp.MustCompile(`(?i)^https?://\S+$`)
	safeRecordRe  = regexp.MustCompile(`[^a-zA-Z0-9_-]`)
	dataURLRe     = regexp.MustCompile(`(?s)^data:([a-zA-Z0-9/+.-]+);base64,(.+)$`)
)

// Server wires HTTP routes, security middleware, authentication, rate limiting, and storage.
type Server struct {
	cfg     config.Config
	store   *store.Store
	auth    *auth.Authenticator
	limiter *auth.RateLimiter
	logger  *slog.Logger
	handler http.Handler
}

// New constructs a configured HTTP Server ready to be mounted on net/http.Server or httptest.
func New(cfg config.Config, st *store.Store, logger *slog.Logger) (*Server, error) {
	if st == nil {
		return nil, errors.New("server: store must not be nil")
	}
	authenticator, err := auth.NewAuthenticator(cfg.APIToken)
	if err != nil {
		return nil, fmt.Errorf("server: auth init: %w", err)
	}
	if logger == nil {
		logger = slog.New(slog.NewJSONHandler(io.Discard, nil))
	}

	limiter := auth.NewRateLimiter(cfg.RateLimitRPS, cfg.RateLimitBurst, cfg.TrustProxy)
	s := &Server{
		cfg:     cfg,
		store:   st,
		auth:    authenticator,
		limiter: limiter,
		logger:  logger,
	}

	mux := http.NewServeMux()
	// V1 compatible routes (cloudflare/worker.js parity)
	mux.HandleFunc("GET /api/health", s.handleHealth)
	mux.HandleFunc("POST /api/push", s.handleV1Push)
	mux.HandleFunc("GET /api/pull", s.handleV1Pull)
	mux.HandleFunc("POST /api/ack", s.handleV1Ack)
	mux.HandleFunc("POST /api/sync/snapshot", s.handleSyncSnapshot)
	mux.HandleFunc("GET /api/mobile/feed", s.handleMobileFeed)
	mux.HandleFunc("GET /api/mobile/schedule", s.handleMobileSchedule)
	mux.HandleFunc("GET /api/asset/{key}", s.handleAsset)

	// Zero-trust E2EE blind-relay routes (§7.3)
	mux.HandleFunc("POST /api/v1/e2ee/push", s.handleE2EEPush)
	mux.HandleFunc("GET /api/v1/e2ee/pull", s.handleE2EEPull)
	mux.HandleFunc("GET /api/v1/e2ee/blob/{id}", s.handleE2EEBlob)
	mux.HandleFunc("POST /api/v1/e2ee/ack", s.handleE2EEAck)

	// Unified JSON 404 for unknown routes (after auth)
	mux.HandleFunc("/", func(w http.ResponseWriter, r *http.Request) {
		auth.WriteError(w, http.StatusNotFound, "not_found")
	})

	protected := auth.Protect(s.auth, s.limiter, mux)
	s.handler = s.recoverMiddleware(s.logMiddleware(s.securityAndCORSMiddleware(protected)))
	return s, nil
}

// Handler returns the root http.Handler.
func (s *Server) Handler() http.Handler {
	return s.handler
}

// RateLimiter returns the active rate limiter (useful for test clock injection).
func (s *Server) RateLimiter() *auth.RateLimiter {
	return s.limiter
}

// ServeHTTP delegates to the composed middleware + router stack.
func (s *Server) ServeHTTP(w http.ResponseWriter, r *http.Request) {
	s.handler.ServeHTTP(w, r)
}

func (s *Server) securityAndCORSMiddleware(next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("X-Content-Type-Options", "nosniff")
		w.Header().Set("X-Frame-Options", "DENY")
		w.Header().Set("Referrer-Policy", "no-referrer")
		w.Header().Set("X-Zhishu-Protocol", strconv.Itoa(protocolVersion))

		if s.cfg.AllowedOrigin != "" {
			w.Header().Set("Access-Control-Allow-Origin", s.cfg.AllowedOrigin)
			w.Header().Set("Access-Control-Allow-Headers", "Authorization, Content-Type, X-Zhishu-Protocol, X-Device-Id")
			w.Header().Set("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
			w.Header().Set("Vary", "Origin")
		}

		if r.Method == http.MethodOptions {
			w.WriteHeader(http.StatusNoContent)
			return
		}

		next.ServeHTTP(w, r)
	})
}

type statusRecorder struct {
	http.ResponseWriter
	status int
	bytes  int
}

func (sr *statusRecorder) WriteHeader(code int) {
	sr.status = code
	sr.ResponseWriter.WriteHeader(code)
}

func (sr *statusRecorder) Write(p []byte) (int, error) {
	if sr.status == 0 {
		sr.status = http.StatusOK
	}
	n, err := sr.ResponseWriter.Write(p)
	sr.bytes += n
	return n, err
}

// logMiddleware logs strictly non-sensitive request metadata (never tokens, headers, queries, or bodies).
func (s *Server) logMiddleware(next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		start := time.Now()
		rec := &statusRecorder{ResponseWriter: w}
		next.ServeHTTP(rec, r)
		if rec.status == 0 {
			rec.status = http.StatusOK
		}
		s.logger.Info("http_request",
			"method", r.Method,
			"path", r.URL.Path,
			"status", rec.status,
			"bytes", rec.bytes,
			"duration_ms", time.Since(start).Milliseconds(),
		)
	})
}

func (s *Server) recoverMiddleware(next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		defer func() {
			if rec := recover(); rec != nil {
				s.logger.Error("http_panic_recovered",
					"method", r.Method,
					"path", r.URL.Path,
				)
				auth.WriteError(w, http.StatusInternalServerError, "internal_error")
			}
		}()
		next.ServeHTTP(w, r)
	})
}

// GET /api/health
func (s *Server) handleHealth(w http.ResponseWriter, r *http.Request) {
	used, limit := s.store.Usage()
	auth.WriteJSON(w, http.StatusOK, map[string]any{
		"ok":                  true,
		"service":             serviceName,
		"protocol":            protocolVersion,
		"require_e2ee":        s.cfg.RequireE2EE,
		"ts":                  formatISO(s.store.Now()),
		"storage_used_bytes":  used,
		"storage_limit_bytes": limit,
	})
}

type decodedImage struct {
	bytes []byte
	mime  string
	ext   string
}

type v1PushJSONRequest struct {
	Text        string `json:"text"`
	URL         string `json:"url"`
	SourceApp   string `json:"source_app"`
	Kind        string `json:"kind"`
	ImageBase64 string `json:"image_base64"`
	ImageMIME   string `json:"image_mime"`
}

// POST /api/push
func (s *Server) handleV1Push(w http.ResponseWriter, r *http.Request) {
	if s.cfg.RequireE2EE {
		auth.WriteError(w, http.StatusForbidden, "e2ee_required")
		return
	}

	var text, rawURL, sourceApp, explicitKind string
	var img *decodedImage

	contentType := strings.ToLower(r.Header.Get("Content-Type"))
	if strings.Contains(contentType, "multipart/form-data") {
		r.Body = http.MaxBytesReader(w, r.Body, config.MaxV1ImageBytes+2*1024*1024)
		if err := r.ParseMultipartForm(multipartMemoryBytes); err != nil {
			if isBodyTooLarge(err) {
				auth.WriteError(w, http.StatusRequestEntityTooLarge, "image_too_large")
				return
			}
			auth.WriteError(w, http.StatusBadRequest, "invalid_multipart")
			return
		}
		if r.MultipartForm != nil {
			defer func() { _ = r.MultipartForm.RemoveAll() }()
		}

		text = strings.TrimSpace(r.FormValue("text"))
		rawURL = strings.TrimSpace(r.FormValue("url"))
		sourceApp = strings.TrimSpace(r.FormValue("source_app"))
		explicitKind = strings.TrimSpace(r.FormValue("kind"))

		file, header, err := r.FormFile("image")
		if errors.Is(err, http.ErrMissingFile) {
			file, header, err = r.FormFile("file")
		}
		if err == nil && file != nil {
			defer func() { _ = file.Close() }()
			parsedImg, status, code := readMultipartImage(file, header.Header.Get("Content-Type"))
			if code != "" {
				auth.WriteError(w, status, code)
				return
			}
			img = parsedImg
		} else if err != nil && !errors.Is(err, http.ErrMissingFile) {
			auth.WriteError(w, http.StatusBadRequest, "invalid_multipart")
			return
		} else if b64 := r.FormValue("image_base64"); strings.TrimSpace(b64) != "" {
			parsedImg, status, code := decodeBase64Image(b64, r.FormValue("image_mime"))
			if code != "" {
				auth.WriteError(w, status, code)
				return
			}
			img = parsedImg
		}
	} else {
		r.Body = http.MaxBytesReader(w, r.Body, config.MaxV1JSONBodyBytes)
		var req v1PushJSONRequest
		if err := decodeJSONBody(r.Body, &req); err != nil {
			if isBodyTooLarge(err) {
				auth.WriteError(w, http.StatusRequestEntityTooLarge, "image_too_large")
				return
			}
			auth.WriteError(w, http.StatusBadRequest, "invalid_json")
			return
		}
		text = strings.TrimSpace(req.Text)
		rawURL = strings.TrimSpace(req.URL)
		sourceApp = strings.TrimSpace(req.SourceApp)
		explicitKind = strings.TrimSpace(req.Kind)
		if strings.TrimSpace(req.ImageBase64) != "" {
			parsedImg, status, code := decodeBase64Image(req.ImageBase64, req.ImageMIME)
			if code != "" {
				auth.WriteError(w, status, code)
				return
			}
			img = parsedImg
		}
	}

	if sourceApp == "" {
		sourceApp = "iphone"
	}
	sourceApp = truncateRunes(sourceApp, 64)

	combinedText := joinNonEmpty("\n", text, rawURL)
	if combinedText == "" && img == nil {
		auth.WriteError(w, http.StatusBadRequest, "empty_payload")
		return
	}

	id, err := newUUID()
	if err != nil {
		auth.WriteError(w, http.StatusInternalServerError, "internal_error")
		return
	}

	var assetKey string
	var assetData []byte
	var assetMIME string
	if img != nil {
		assetKey = id + "." + img.ext
		assetData = img.bytes
		assetMIME = img.mime
	}

	kind := inferPushKind(explicitKind, combinedText, rawURL, img != nil)
	now := s.store.Now()
	createdAt := formatISO(now)

	saved, err := s.store.PushV1(store.InboxItem{
		ID:          id,
		Kind:        kind,
		PayloadText: combinedText,
		SourceApp:   sourceApp,
		Status:      "pending",
		CreatedAt:   createdAt,
		ExpiresAt:   now.Add(s.cfg.MaxTTL),
	}, assetKey, assetData, assetMIME)
	if err != nil {
		if errors.Is(err, store.ErrStorageFull) {
			auth.WriteError(w, http.StatusInsufficientStorage, "insufficient_storage")
			return
		}
		s.logger.Error("v1_push_failed")
		auth.WriteError(w, http.StatusInternalServerError, "internal_error")
		return
	}

	auth.WriteJSON(w, http.StatusOK, map[string]any{
		"ok":           true,
		"id":           saved.ID,
		"kind":         saved.Kind,
		"image_r2_key": saved.ImageR2Key,
		"created_at":   saved.CreatedAt,
	})
}

// GET /api/pull
func (s *Server) handleV1Pull(w http.ResponseWriter, r *http.Request) {
	limit := parseLimitQuery(r, 100, 100)
	items := s.store.PullV1(limit)
	auth.WriteJSON(w, http.StatusOK, map[string]any{
		"ok":    true,
		"items": items,
		"count": len(items),
	})
}

type ackRequest struct {
	IDs []string `json:"ids"`
}

// POST /api/ack
func (s *Server) handleV1Ack(w http.ResponseWriter, r *http.Request) {
	r.Body = http.MaxBytesReader(w, r.Body, maxAckBodyBytes)
	var req ackRequest
	if err := decodeJSONBody(r.Body, &req); err != nil {
		if isBodyTooLarge(err) {
			auth.WriteError(w, http.StatusRequestEntityTooLarge, "payload_too_large")
			return
		}
		auth.WriteError(w, http.StatusBadRequest, "invalid_json")
		return
	}
	if req.IDs == nil {
		auth.WriteError(w, http.StatusBadRequest, "ids_array_required")
		return
	}

	ids := cleanIDs(req.IDs, maxAckIDs)
	acked, err := s.store.AckV1(ids)
	if err != nil {
		s.logger.Error("v1_ack_failed")
		auth.WriteError(w, http.StatusInternalServerError, "internal_error")
		return
	}

	auth.WriteJSON(w, http.StatusOK, map[string]any{
		"ok":    true,
		"acked": acked,
	})
}

type snapshotCardDTO struct {
	RecordID     string  `json:"record_id"`
	Platform     string  `json:"platform"`
	SourceSub    string  `json:"source_sub"`
	Category     string  `json:"category"`
	Title        string  `json:"title"`
	OneLiner     string  `json:"one_liner"`
	DensityScore float64 `json:"density_score"`
	ThumbR2Key   string  `json:"thumb_r2_key"`
	ThumbBase64  string  `json:"thumb_base64"`
	ThumbMIME    string  `json:"thumb_mime"`
	SourceURL    string  `json:"source_url"`
	UpdatedAt    string  `json:"updated_at"`
}

type snapshotScheduleDTO struct {
	ID            string `json:"id"`
	Title         string `json:"title"`
	Kind          string `json:"kind"`
	StartAt       string `json:"start_at"`
	EndAt         string `json:"end_at"`
	Location      string `json:"location"`
	SourceLabel   string `json:"source_label"`
	EvidenceQuote string `json:"evidence_quote"`
	Status        string `json:"status"`
	UpdatedAt     string `json:"updated_at"`
}

type syncSnapshotRequest struct {
	Cards     []snapshotCardDTO     `json:"cards"`
	Schedules []snapshotScheduleDTO `json:"schedules"`
}

// POST /api/sync/snapshot
func (s *Server) handleSyncSnapshot(w http.ResponseWriter, r *http.Request) {
	r.Body = http.MaxBytesReader(w, r.Body, maxSnapshotBodyBytes)
	var req syncSnapshotRequest
	if err := decodeJSONBody(r.Body, &req); err != nil {
		if isBodyTooLarge(err) {
			auth.WriteError(w, http.StatusRequestEntityTooLarge, "payload_too_large")
			return
		}
		auth.WriteError(w, http.StatusBadRequest, "invalid_json")
		return
	}

	nowISO := formatISO(s.store.Now())

	rawCards := req.Cards
	if len(rawCards) > maxSnapshotCards {
		rawCards = rawCards[:maxSnapshotCards]
	}
	cardInputs := make([]store.SnapshotCardInput, 0, len(rawCards))
	for _, c := range rawCards {
		recordID := strings.TrimSpace(c.RecordID)
		if recordID == "" {
			continue
		}
		thumbKey := strings.TrimSpace(c.ThumbR2Key)
		if thumbKey != "" && !store.IsSafeKey(thumbKey) {
			thumbKey = ""
		}

		var thumbData []byte
		var thumbMIME string
		if strings.TrimSpace(c.ThumbBase64) != "" {
			fallbackMIME := strings.TrimSpace(c.ThumbMIME)
			if fallbackMIME == "" {
				fallbackMIME = "image/jpeg"
			}
			if img, _, code := decodeBase64Image(c.ThumbBase64, fallbackMIME); code == "" && img != nil {
				safeID := safeRecordRe.ReplaceAllString(recordID, "_")
				safeID = truncateRunes(safeID, 64)
				candidateKey := "thumb_" + safeID + "." + img.ext
				if store.IsSafeKey(candidateKey) {
					thumbKey = candidateKey
					thumbData = img.bytes
					thumbMIME = img.mime
				}
			}
		}

		updatedAt := strings.TrimSpace(c.UpdatedAt)
		if updatedAt == "" {
			updatedAt = nowISO
		}
		cardInputs = append(cardInputs, store.SnapshotCardInput{
			Card: store.MobileCard{
				RecordID:     recordID,
				Platform:     c.Platform,
				SourceSub:    c.SourceSub,
				Category:     c.Category,
				Title:        c.Title,
				OneLiner:     c.OneLiner,
				DensityScore: int(c.DensityScore),
				ThumbR2Key:   thumbKey,
				SourceURL:    c.SourceURL,
				UpdatedAt:    updatedAt,
			},
			ThumbData: thumbData,
			ThumbMIME: thumbMIME,
		})
	}

	rawSchedules := req.Schedules
	if len(rawSchedules) > maxSnapshotSchedules {
		rawSchedules = rawSchedules[:maxSnapshotSchedules]
	}
	schedules := make([]store.MobileSchedule, 0, len(rawSchedules))
	for _, item := range rawSchedules {
		if strings.TrimSpace(item.Title) == "" {
			continue
		}
		id := strings.TrimSpace(item.ID)
		if id == "" {
			genID, err := newUUID()
			if err != nil {
				auth.WriteError(w, http.StatusInternalServerError, "internal_error")
				return
			}
			id = genID
		}
		kind := "event"
		if item.Kind == "prep_task" {
			kind = "prep_task"
		}
		status := strings.TrimSpace(item.Status)
		if status == "" {
			status = "open"
		}
		updatedAt := strings.TrimSpace(item.UpdatedAt)
		if updatedAt == "" {
			updatedAt = nowISO
		}
		schedules = append(schedules, store.MobileSchedule{
			ID:            id,
			Title:         item.Title,
			Kind:          kind,
			StartAt:       item.StartAt,
			EndAt:         item.EndAt,
			Location:      item.Location,
			SourceLabel:   item.SourceLabel,
			EvidenceQuote: item.EvidenceQuote,
			Status:        status,
			UpdatedAt:     updatedAt,
		})
	}

	syncedCards, syncedSchedules, err := s.store.SyncSnapshot(cardInputs, schedules)
	if err != nil {
		if errors.Is(err, store.ErrStorageFull) {
			auth.WriteError(w, http.StatusInsufficientStorage, "insufficient_storage")
			return
		}
		s.logger.Error("sync_snapshot_failed")
		auth.WriteError(w, http.StatusInternalServerError, "internal_error")
		return
	}

	auth.WriteJSON(w, http.StatusOK, map[string]any{
		"ok":        true,
		"cards":     syncedCards,
		"schedules": syncedSchedules,
	})
}

// GET /api/mobile/feed
func (s *Server) handleMobileFeed(w http.ResponseWriter, r *http.Request) {
	items := s.store.ListFeed(30)
	auth.WriteJSON(w, http.StatusOK, map[string]any{
		"ok":      true,
		"items":   items,
		"results": items,
	})
}

// GET /api/mobile/schedule
func (s *Server) handleMobileSchedule(w http.ResponseWriter, r *http.Request) {
	items := s.store.ListSchedule()
	auth.WriteJSON(w, http.StatusOK, map[string]any{
		"ok":      true,
		"items":   items,
		"results": items,
	})
}

// GET /api/asset/{key}
func (s *Server) handleAsset(w http.ResponseWriter, r *http.Request) {
	key := r.PathValue("key")
	data, mimeType, err := s.store.GetAsset(key)
	if err != nil {
		switch {
		case errors.Is(err, store.ErrInvalidKey):
			auth.WriteError(w, http.StatusBadRequest, "invalid_asset_key")
		case errors.Is(err, store.ErrNotFound):
			auth.WriteError(w, http.StatusNotFound, "not_found")
		default:
			auth.WriteError(w, http.StatusInternalServerError, "internal_error")
		}
		return
	}

	w.Header().Set("Content-Type", mimeType)
	w.Header().Set("X-Content-Type-Options", "nosniff")
	w.Header().Set("Cache-Control", "private, max-age=300")
	w.WriteHeader(http.StatusOK)
	_, _ = w.Write(data)
}

// POST /api/v1/e2ee/push
func (s *Server) handleE2EEPush(w http.ResponseWriter, r *http.Request) {
	var envRaw []byte
	var blob []byte

	contentType := strings.ToLower(r.Header.Get("Content-Type"))
	if strings.Contains(contentType, "multipart/form-data") {
		r.Body = http.MaxBytesReader(w, r.Body, config.MaxE2EEPayloadBytes+256*1024)
		if err := r.ParseMultipartForm(multipartMemoryBytes); err != nil {
			if isBodyTooLarge(err) {
				auth.WriteError(w, http.StatusRequestEntityTooLarge, "payload_too_large")
				return
			}
			auth.WriteError(w, http.StatusBadRequest, "invalid_multipart")
			return
		}
		if r.MultipartForm != nil {
			defer func() { _ = r.MultipartForm.RemoveAll() }()
		}

		if val := strings.TrimSpace(r.FormValue("envelope")); val != "" {
			envRaw = []byte(val)
		} else if envFile, _, err := r.FormFile("envelope"); err == nil && envFile != nil {
			defer func() { _ = envFile.Close() }()
			limited, readErr := io.ReadAll(io.LimitReader(envFile, config.MaxE2EEPayloadBytes+1))
			if readErr != nil {
				auth.WriteError(w, http.StatusBadRequest, "invalid_multipart")
				return
			}
			envRaw = limited
		}

		if blobFile, _, err := r.FormFile("blob"); err == nil && blobFile != nil {
			defer func() { _ = blobFile.Close() }()
			limited, readErr := io.ReadAll(io.LimitReader(blobFile, config.MaxE2EEPayloadBytes+1))
			if readErr != nil {
				auth.WriteError(w, http.StatusBadRequest, "invalid_multipart")
				return
			}
			blob = limited
		} else if err != nil && !errors.Is(err, http.ErrMissingFile) {
			auth.WriteError(w, http.StatusBadRequest, "invalid_multipart")
			return
		}
	} else {
		r.Body = http.MaxBytesReader(w, r.Body, config.MaxE2EEPayloadBytes+1)
		raw, err := io.ReadAll(r.Body)
		if err != nil {
			if isBodyTooLarge(err) {
				auth.WriteError(w, http.StatusRequestEntityTooLarge, "payload_too_large")
				return
			}
			auth.WriteError(w, http.StatusBadRequest, "invalid_json")
			return
		}
		envRaw = raw
	}

	if int64(len(envRaw))+int64(len(blob)) > config.MaxE2EEPayloadBytes {
		auth.WriteError(w, http.StatusRequestEntityTooLarge, "payload_too_large")
		return
	}
	if len(envRaw) == 0 {
		auth.WriteError(w, http.StatusBadRequest, "missing_envelope")
		return
	}

	var env store.E2EEEnvelope
	if err := json.Unmarshal(envRaw, &env); err != nil {
		auth.WriteError(w, http.StatusBadRequest, "invalid_json")
		return
	}

	// Strict zero-trust envelope validation (§7.3).
	if env.SchemaVersion != 1 {
		auth.WriteError(w, http.StatusBadRequest, "unsupported_schema_version")
		return
	}
	enc := strings.ToLower(strings.TrimSpace(env.Enc))
	if enc == "none" {
		auth.WriteError(w, http.StatusForbidden, "e2ee_required")
		return
	}
	if enc != "aes-256-gcm" {
		auth.WriteError(w, http.StatusBadRequest, "unsupported_encryption")
		return
	}
	env.Enc = "aes-256-gcm"

	env.Nonce = strings.TrimSpace(env.Nonce)
	env.AAD = strings.TrimSpace(env.AAD)
	env.Ciphertext = strings.TrimSpace(env.Ciphertext)
	env.KDF = truncateRunes(strings.TrimSpace(env.KDF), 128)
	env.KeyID = truncateRunes(strings.TrimSpace(env.KeyID), 128)

	if env.Nonce == "" {
		auth.WriteError(w, http.StatusBadRequest, "missing_nonce")
		return
	}
	if env.AAD == "" {
		auth.WriteError(w, http.StatusBadRequest, "missing_aad")
		return
	}
	if env.Ciphertext == "" && len(blob) == 0 {
		auth.WriteError(w, http.StatusBadRequest, "empty_ciphertext")
		return
	}

	env.CaptureID = strings.TrimSpace(env.CaptureID)
	if env.CaptureID == "" {
		genID, err := newUUID()
		if err != nil {
			auth.WriteError(w, http.StatusInternalServerError, "internal_error")
			return
		}
		env.CaptureID = genID
	} else if !store.IsSafeKey(env.CaptureID) {
		auth.WriteError(w, http.StatusBadRequest, "invalid_capture_id")
		return
	}

	now := s.store.Now()
	createdAt := now
	if rawCreated := strings.TrimSpace(env.CreatedAt); rawCreated != "" {
		parsed, err := parseISO(rawCreated)
		if err != nil {
			auth.WriteError(w, http.StatusBadRequest, "invalid_created_at")
			return
		}
		createdAt = parsed.UTC()
	}

	expiresAt := now.Add(s.cfg.DefaultTTL)
	if rawExpires := strings.TrimSpace(env.ExpiresAt); rawExpires != "" {
		parsed, err := parseISO(rawExpires)
		if err != nil {
			auth.WriteError(w, http.StatusBadRequest, "invalid_expires_at")
			return
		}
		expiresAt = parsed.UTC()
	}
	if !expiresAt.After(now) {
		auth.WriteError(w, http.StatusBadRequest, "already_expired")
		return
	}

	ttlClamped := false
	maxExpires := now.Add(s.cfg.MaxTTL)
	if expiresAt.After(maxExpires) {
		expiresAt = maxExpires
		ttlClamped = true
	}

	env.CreatedAt = formatISO(createdAt)
	env.ExpiresAt = formatISO(expiresAt)

	deviceID := auth.SanitizeDeviceID(r.Header.Get("X-Device-Id"))
	meta, err := s.store.PushE2EE(env, deviceID, createdAt, expiresAt, blob)
	if err != nil {
		switch {
		case errors.Is(err, store.ErrStorageFull):
			auth.WriteError(w, http.StatusInsufficientStorage, "insufficient_storage")
		case errors.Is(err, store.ErrInvalidKey):
			auth.WriteError(w, http.StatusBadRequest, "invalid_capture_id")
		default:
			s.logger.Error("e2ee_push_failed")
			auth.WriteError(w, http.StatusInternalServerError, "internal_error")
		}
		return
	}

	var blobURL *string
	if meta.HasBlob {
		u := "/api/v1/e2ee/blob/" + url.PathEscape(meta.ID)
		blobURL = &u
	}

	auth.WriteJSON(w, http.StatusOK, map[string]any{
		"ok":          true,
		"id":          meta.ID,
		"capture_id":  meta.ID,
		"created_at":  env.CreatedAt,
		"expires_at":  env.ExpiresAt,
		"ttl_clamped": ttlClamped,
		"has_blob":    meta.HasBlob,
		"blob_size":   meta.BlobLen,
		"blob_url":    blobURL,
	})
}

// GET /api/v1/e2ee/pull
func (s *Server) handleE2EEPull(w http.ResponseWriter, r *http.Request) {
	limit := parseLimitQuery(r, 100, 100)
	items, err := s.store.PullE2EE(limit)
	if err != nil {
		s.logger.Error("e2ee_pull_failed")
		auth.WriteError(w, http.StatusInternalServerError, "internal_error")
		return
	}
	auth.WriteJSON(w, http.StatusOK, map[string]any{
		"ok":    true,
		"items": items,
		"count": len(items),
	})
}

// GET /api/v1/e2ee/blob/{id}
func (s *Server) handleE2EEBlob(w http.ResponseWriter, r *http.Request) {
	id := r.PathValue("id")
	data, err := s.store.GetE2EEBlob(id)
	if err != nil {
		switch {
		case errors.Is(err, store.ErrInvalidKey):
			auth.WriteError(w, http.StatusBadRequest, "invalid_id")
		case errors.Is(err, store.ErrExpired):
			auth.WriteError(w, http.StatusGone, "expired")
		case errors.Is(err, store.ErrNotFound):
			auth.WriteError(w, http.StatusNotFound, "not_found")
		default:
			auth.WriteError(w, http.StatusInternalServerError, "internal_error")
		}
		return
	}

	w.Header().Set("Content-Type", "application/octet-stream")
	w.Header().Set("X-Content-Type-Options", "nosniff")
	w.Header().Set("Cache-Control", "no-store")
	w.WriteHeader(http.StatusOK)
	_, _ = w.Write(data)
}

// POST /api/v1/e2ee/ack
func (s *Server) handleE2EEAck(w http.ResponseWriter, r *http.Request) {
	r.Body = http.MaxBytesReader(w, r.Body, maxAckBodyBytes)
	var req ackRequest
	if err := decodeJSONBody(r.Body, &req); err != nil {
		if isBodyTooLarge(err) {
			auth.WriteError(w, http.StatusRequestEntityTooLarge, "payload_too_large")
			return
		}
		auth.WriteError(w, http.StatusBadRequest, "invalid_json")
		return
	}
	if req.IDs == nil {
		auth.WriteError(w, http.StatusBadRequest, "ids_array_required")
		return
	}

	ids := cleanIDs(req.IDs, maxAckIDs)
	acked, usedBytes, err := s.store.AckE2EE(ids)
	if err != nil {
		s.logger.Error("e2ee_ack_failed")
		auth.WriteError(w, http.StatusInternalServerError, "internal_error")
		return
	}
	_, maxBytes := s.store.Usage()

	auth.WriteJSON(w, http.StatusOK, map[string]any{
		"ok":                true,
		"acked":             acked,
		"used_bytes":        usedBytes,
		"max_storage_bytes": maxBytes,
	})
}

func readMultipartImage(r io.Reader, rawContentType string) (*decodedImage, int, string) {
	mediaType := ""
	if trimmed := strings.TrimSpace(rawContentType); trimmed != "" {
		if parsed, _, err := mime.ParseMediaType(trimmed); err == nil {
			mediaType = strings.ToLower(parsed)
		} else {
			mediaType = strings.ToLower(trimmed)
		}
	}

	// If explicit non-octet-stream MIME is provided, reject unsupported types immediately.
	if mediaType != "" && mediaType != "application/octet-stream" {
		if _, ok := mimeToSpec[mediaType]; !ok {
			return nil, http.StatusBadRequest, "unsupported_image_mime"
		}
	}

	buf, err := io.ReadAll(io.LimitReader(r, config.MaxV1ImageBytes+1))
	if err != nil {
		return nil, http.StatusBadRequest, "invalid_multipart"
	}
	if len(buf) > config.MaxV1ImageBytes {
		return nil, http.StatusRequestEntityTooLarge, "image_too_large"
	}
	if len(buf) == 0 {
		return nil, 0, ""
	}

	if mediaType == "" {
		mediaType = "image/jpeg"
	} else if mediaType == "application/octet-stream" {
		mediaType = strings.ToLower(http.DetectContentType(buf))
	}

	spec, ok := mimeToSpec[mediaType]
	if !ok {
		return nil, http.StatusBadRequest, "unsupported_image_mime"
	}
	return &decodedImage{
		bytes: buf,
		mime:  spec.mime,
		ext:   spec.ext,
	}, 0, ""
}

func decodeBase64Image(rawValue, fallbackMIME string) (*decodedImage, int, string) {
	raw := strings.TrimSpace(rawValue)
	mimeType := strings.ToLower(strings.TrimSpace(fallbackMIME))
	b64 := raw

	if m := dataURLRe.FindStringSubmatch(raw); len(m) == 3 {
		mimeType = strings.ToLower(strings.TrimSpace(m[1]))
		b64 = m[2]
	}
	if mimeType == "" {
		mimeType = "image/jpeg"
	}
	spec, ok := mimeToSpec[mimeType]
	if !ok {
		return nil, http.StatusBadRequest, "unsupported_image_mime"
	}

	cleanB64 := stripWhitespace(b64)
	maxB64Len := ((config.MaxV1ImageBytes * 4) / 3) + 16
	if len(cleanB64) > maxB64Len {
		return nil, http.StatusRequestEntityTooLarge, "image_too_large"
	}

	decoded, err := base64.StdEncoding.DecodeString(cleanB64)
	if err != nil && len(cleanB64)%4 != 0 {
		decoded, err = base64.RawStdEncoding.DecodeString(cleanB64)
	}
	if err != nil {
		return nil, http.StatusBadRequest, "invalid_base64"
	}
	if len(decoded) == 0 || len(decoded) > config.MaxV1ImageBytes {
		if len(decoded) > config.MaxV1ImageBytes {
			return nil, http.StatusRequestEntityTooLarge, "image_too_large"
		}
		return nil, http.StatusBadRequest, "image_size_invalid"
	}

	return &decodedImage{
		bytes: decoded,
		mime:  spec.mime,
		ext:   spec.ext,
	}, 0, ""
}

func inferPushKind(explicitKind, text, rawURL string, hasImage bool) string {
	k := strings.TrimSpace(explicitKind)
	if _, ok := allowedKinds[k]; ok {
		return k
	}
	if rawURL != "" || httpURLOnlyRe.MatchString(text) {
		return "link"
	}
	if hasImage {
		return "image"
	}
	return "text"
}

func decodeJSONBody(r io.Reader, dst any) error {
	dec := json.NewDecoder(r)
	if err := dec.Decode(dst); err != nil {
		return err
	}
	return nil
}

func isBodyTooLarge(err error) bool {
	if err == nil {
		return false
	}
	var maxErr *http.MaxBytesError
	if errors.As(err, &maxErr) {
		return true
	}
	return strings.Contains(err.Error(), "http: request body too large")
}

func parseLimitQuery(r *http.Request, defaultLimit, maxLimit int) int {
	raw := strings.TrimSpace(r.URL.Query().Get("limit"))
	if raw == "" {
		return defaultLimit
	}
	n, err := strconv.Atoi(raw)
	if err != nil || n <= 0 {
		return defaultLimit
	}
	if n > maxLimit {
		return maxLimit
	}
	return n
}

func cleanIDs(raw []string, limit int) []string {
	out := make([]string, 0, len(raw))
	for _, s := range raw {
		trimmed := strings.TrimSpace(s)
		if trimmed == "" {
			continue
		}
		out = append(out, trimmed)
		if len(out) >= limit {
			break
		}
	}
	return out
}

func joinNonEmpty(sep string, parts ...string) string {
	nonEmpty := make([]string, 0, len(parts))
	for _, p := range parts {
		if p != "" {
			nonEmpty = append(nonEmpty, p)
		}
	}
	return strings.Join(nonEmpty, sep)
}

func stripWhitespace(s string) string {
	var b strings.Builder
	b.Grow(len(s))
	for _, r := range s {
		if !unicode.IsSpace(r) {
			b.WriteRune(r)
		}
	}
	return b.String()
}

func truncateRunes(s string, max int) string {
	if max <= 0 {
		return ""
	}
	count := 0
	for idx := range s {
		if count == max {
			return s[:idx]
		}
		count++
	}
	return s
}

func formatISO(t time.Time) string {
	return t.UTC().Format("2006-01-02T15:04:05.000Z")
}

func parseISO(raw string) (time.Time, error) {
	if t, err := time.Parse(time.RFC3339Nano, raw); err == nil {
		return t, nil
	}
	return time.Parse(time.RFC3339, raw)
}

func newUUID() (string, error) {
	var b [16]byte
	if _, err := rand.Read(b[:]); err != nil {
		return "", err
	}
	b[6] = (b[6] & 0x0f) | 0x40
	b[8] = (b[8] & 0x3f) | 0x80
	return fmt.Sprintf("%08x-%04x-%04x-%04x-%012x",
		b[0:4], b[4:6], b[6:8], b[8:10], b[10:16]), nil
}
