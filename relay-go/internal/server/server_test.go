package server_test

import (
	"bytes"
	"crypto/aes"
	"crypto/cipher"
	"crypto/rand"
	"encoding/base64"
	"encoding/json"
	"fmt"
	"io"
	"log/slog"
	"mime/multipart"
	"net/http"
	"net/http/httptest"
	"net/textproto"
	"os"
	"path/filepath"
	"strings"
	"sync"
	"testing"
	"time"

	"zhishu-relay/internal/config"
	"zhishu-relay/internal/server"
	"zhishu-relay/internal/store"
)

const testAPIToken = "zhishu-test-super-secret-token-2026"

// minimal 1x1 PNG header + body bytes for valid image tests.
var samplePNG = []byte{
	0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a,
	0x00, 0x00, 0x00, 0x0d, 0x49, 0x48, 0x44, 0x52,
	0x00, 0x00, 0x00, 0x01, 0x00, 0x00, 0x00, 0x01,
	0x08, 0x06, 0x00, 0x00, 0x00, 0x1f, 0x15, 0xc4,
	0x89, 0x00, 0x00, 0x00, 0x0a, 0x49, 0x44, 0x41,
	0x54, 0x78, 0x9c, 0x63, 0x00, 0x01, 0x00, 0x00,
	0x05, 0x00, 0x01, 0x0d, 0x0a, 0x2d, 0xb4, 0x00,
	0x00, 0x00, 0x00, 0x49, 0x45, 0x4e, 0x44, 0xae,
	0x42, 0x60, 0x82,
}

type syncBuffer struct {
	mu  sync.Mutex
	buf bytes.Buffer
}

func (b *syncBuffer) Write(p []byte) (int, error) {
	b.mu.Lock()
	defer b.mu.Unlock()
	return b.buf.Write(p)
}

func (b *syncBuffer) String() string {
	b.mu.Lock()
	defer b.mu.Unlock()
	return b.buf.String()
}

type testEnv struct {
	srv    *server.Server
	st     *store.Store
	cfg    config.Config
	logBuf *syncBuffer
	mu     sync.Mutex
	clock  time.Time
}

func newTestEnv(t *testing.T, mutate func(*config.Config)) *testEnv {
	t.Helper()
	dir := t.TempDir()
	cfg := config.Config{
		ListenAddr:        ":0",
		APIToken:          testAPIToken,
		DataDir:           dir,
		RequireE2EE:       false,
		MaxStorageMB:      16,
		MaxStorageBytes:   16 * 1024 * 1024,
		MaxTTL:            168 * time.Hour,
		DefaultTTL:        24 * time.Hour,
		SweepInterval:     5 * time.Minute,
		AllowedOrigin:     "",
		RateLimitRPS:      1000,
		RateLimitBurst:    1000,
		TrustProxy:        false,
		ReadHeaderTimeout: 5 * time.Second,
		ReadTimeout:       10 * time.Second,
		WriteTimeout:      10 * time.Second,
		IdleTimeout:       10 * time.Second,
		ShutdownTimeout:   5 * time.Second,
	}
	if mutate != nil {
		mutate(&cfg)
	}

	st, err := store.Open(store.Options{
		DataDir:         cfg.DataDir,
		MaxStorageBytes: cfg.MaxStorageBytes,
		MaxTTL:          cfg.MaxTTL,
		DefaultTTL:      cfg.DefaultTTL,
	})
	if err != nil {
		t.Fatalf("store.Open failed: %v", err)
	}

	env := &testEnv{
		st:     st,
		cfg:    cfg,
		logBuf: &syncBuffer{},
		clock:  time.Date(2026, 12, 10, 12, 0, 0, 0, time.UTC),
	}
	st.SetClock(env.now)

	logger := slog.New(slog.NewJSONHandler(env.logBuf, &slog.HandlerOptions{Level: slog.LevelInfo}))
	srv, err := server.New(cfg, st, logger)
	if err != nil {
		t.Fatalf("server.New failed: %v", err)
	}
	srv.RateLimiter().SetClock(env.now)
	env.srv = srv
	return env
}

func (e *testEnv) now() time.Time {
	e.mu.Lock()
	defer e.mu.Unlock()
	return e.clock
}

func (e *testEnv) advance(d time.Duration) {
	e.mu.Lock()
	e.clock = e.clock.Add(d)
	e.mu.Unlock()
}

func (e *testEnv) do(method, target string, body io.Reader, contentType string, headers map[string]string) *httptest.ResponseRecorder {
	req := httptest.NewRequest(method, target, body)
	req.Header.Set("Authorization", "Bearer "+testAPIToken)
	if contentType != "" {
		req.Header.Set("Content-Type", contentType)
	}
	for k, v := range headers {
		if v == "" {
			req.Header.Del(k)
		} else {
			req.Header.Set(k, v)
		}
	}
	rec := httptest.NewRecorder()
	e.srv.ServeHTTP(rec, req)
	return rec
}

func decodeJSONMap(t *testing.T, body []byte) map[string]any {
	t.Helper()
	var m map[string]any
	if err := json.Unmarshal(body, &m); err != nil {
		t.Fatalf("expected valid JSON, got %q: %v", string(body), err)
	}
	return m
}

func encryptAES256GCM(t *testing.T, key, plaintext, aad []byte) (nonceB64, ctB64 string) {
	t.Helper()
	block, err := aes.NewCipher(key)
	if err != nil {
		t.Fatalf("aes.NewCipher: %v", err)
	}
	gcm, err := cipher.NewGCM(block)
	if err != nil {
		t.Fatalf("cipher.NewGCM: %v", err)
	}
	nonce := make([]byte, gcm.NonceSize())
	if _, err := rand.Read(nonce); err != nil {
		t.Fatalf("rand.Read: %v", err)
	}
	ct := gcm.Seal(nil, nonce, plaintext, aad)
	return base64.StdEncoding.EncodeToString(nonce), base64.StdEncoding.EncodeToString(ct)
}

func TestConfigFailFastWithoutToken(t *testing.T) {
	if _, err := config.Load(func(string) string { return "" }); err == nil {
		t.Fatal("expected config.Load to fail when ZHISHU_API_TOKEN is empty")
	}
	if _, err := config.Load(func(k string) string {
		if k == "ZHISHU_API_TOKEN" {
			return "   \t  "
		}
		return ""
	}); err == nil {
		t.Fatal("expected config.Load to fail when ZHISHU_API_TOKEN is blank whitespace")
	}

	cfg, err := config.Load(func(k string) string {
		switch k {
		case "ZHISHU_API_TOKEN":
			return "strong-secret-token"
		case "ZHISHU_REQUIRE_E2EE":
			return "true"
		case "ZHISHU_MAX_STORAGE_MB":
			return "256"
		case "ZHISHU_MAX_TTL_HOURS":
			return "48"
		default:
			return ""
		}
	})
	if err != nil {
		t.Fatalf("unexpected config.Load error: %v", err)
	}
	if !cfg.RequireE2EE || cfg.MaxStorageMB != 256 || cfg.MaxTTL != 48*time.Hour {
		t.Fatalf("unexpected parsed config: %+v", cfg)
	}
	if strings.Contains(cfg.SafeSummary(), "strong-secret-token") {
		t.Fatal("SafeSummary must never leak ZHISHU_API_TOKEN")
	}
}

func TestConstantTimeAuthAndZeroSensitiveLogs(t *testing.T) {
	env := newTestEnv(t, nil)

	cases := []struct {
		name   string
		header string
	}{
		{"missing_header", ""},
		{"basic_scheme", "Basic dXNlcjpwYXNz"},
		{"empty_bearer", "Bearer    "},
		{"wrong_token_same_len", "Bearer " + strings.Repeat("x", len(testAPIToken))},
		{"prefix_token", "Bearer " + testAPIToken[:len(testAPIToken)-1]},
		{"suffix_extra", "Bearer " + testAPIToken + "extra"},
	}

	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			rec := env.do(http.MethodGet, "/api/health", nil, "", map[string]string{
				"Authorization": tc.header,
			})
			if rec.Code != http.StatusUnauthorized {
				t.Fatalf("expected 401, got %d (%s)", rec.Code, rec.Body.String())
			}
			body := decodeJSONMap(t, rec.Body.Bytes())
			if body["error"] != "unauthorized" {
				t.Fatalf("expected error=unauthorized, got %v", body["error"])
			}
		})
	}

	// Valid token on /api/health
	rec := env.do(http.MethodGet, "/api/health?secret_query=do_not_log", nil, "", nil)
	if rec.Code != http.StatusOK {
		t.Fatalf("expected 200 on /api/health, got %d (%s)", rec.Code, rec.Body.String())
	}
	body := decodeJSONMap(t, rec.Body.Bytes())
	if body["ok"] != true || body["service"] != "zhishu-relay-go" || body["require_e2ee"] != false {
		t.Fatalf("unexpected health body: %v", body)
	}
	if body["protocol"] != float64(1) {
		t.Fatalf("expected protocol=1, got %v", body["protocol"])
	}

	// Verify logs never contain token, Bearer, or query parameters.
	logs := env.logBuf.String()
	for _, forbidden := range []string{testAPIToken, "Bearer", "secret_query", "do_not_log"} {
		if strings.Contains(logs, forbidden) {
			t.Fatalf("log output leaked sensitive string %q: %s", forbidden, logs)
		}
	}
}

func TestRateLimitByDeviceAndIP(t *testing.T) {
	env := newTestEnv(t, func(cfg *config.Config) {
		cfg.RateLimitRPS = 1
		cfg.RateLimitBurst = 2
	})

	// Device A exhausts its burst of 2.
	for i := 0; i < 2; i++ {
		rec := env.do(http.MethodGet, "/api/health", nil, "", map[string]string{"X-Device-Id": "device-a"})
		if rec.Code != http.StatusOK {
			t.Fatalf("request %d for device-a failed: %d", i, rec.Code)
		}
	}
	rec := env.do(http.MethodGet, "/api/health", nil, "", map[string]string{"X-Device-Id": "device-a"})
	if rec.Code != http.StatusTooManyRequests {
		t.Fatalf("expected 429 for device-a, got %d", rec.Code)
	}
	if rec.Header().Get("Retry-After") == "" {
		t.Fatal("expected Retry-After header on 429 response")
	}

	// Device B from the same test IP still has its own independent bucket.
	recB := env.do(http.MethodGet, "/api/health", nil, "", map[string]string{"X-Device-Id": "device-b"})
	if recB.Code != http.StatusOK {
		t.Fatalf("expected device-b to succeed independently, got %d", recB.Code)
	}

	// Unauthenticated brute-force rotating X-Device-Id is still throttled by IP.
	for i := 0; i < 2; i++ {
		r := env.do(http.MethodGet, "/api/health", nil, "", map[string]string{
			"Authorization": "Bearer wrong-token",
			"X-Device-Id":   fmt.Sprintf("attacker-%d", i),
		})
		if r.Code != http.StatusUnauthorized {
			t.Fatalf("expected 401 before IP burst exhausted, got %d", r.Code)
		}
	}
	r3 := env.do(http.MethodGet, "/api/health", nil, "", map[string]string{
		"Authorization": "Bearer wrong-token",
		"X-Device-Id":   "attacker-rotated",
	})
	if r3.Code != http.StatusTooManyRequests {
		t.Fatalf("expected 429 for unauthenticated IP flood even with rotated X-Device-Id, got %d", r3.Code)
	}
}

func TestOptionalCORSAndSecurityHeaders(t *testing.T) {
	// Default: no CORS origin header, security headers present.
	envNoCORS := newTestEnv(t, nil)
	rec := envNoCORS.do(http.MethodGet, "/api/health", nil, "", nil)
	if rec.Header().Get("Access-Control-Allow-Origin") != "" {
		t.Fatalf("expected empty Access-Control-Allow-Origin by default, got %q", rec.Header().Get("Access-Control-Allow-Origin"))
	}
	if rec.Header().Get("X-Content-Type-Options") != "nosniff" || rec.Header().Get("X-Frame-Options") != "DENY" {
		t.Fatalf("missing security headers: %v", rec.Header())
	}

	// Configured CORS origin + OPTIONS preflight without auth.
	envCORS := newTestEnv(t, func(cfg *config.Config) {
		cfg.AllowedOrigin = "https://pwa.zhishu.example"
	})
	optReq := httptest.NewRequest(http.MethodOptions, "/api/push", nil)
	optRec := httptest.NewRecorder()
	envCORS.srv.ServeHTTP(optRec, optReq)
	if optRec.Code != http.StatusNoContent {
		t.Fatalf("expected 204 for OPTIONS preflight, got %d", optRec.Code)
	}
	if optRec.Header().Get("Access-Control-Allow-Origin") != "https://pwa.zhishu.example" {
		t.Fatalf("unexpected CORS origin: %q", optRec.Header().Get("Access-Control-Allow-Origin"))
	}
}

func TestV1PushPullAckAndOrphanAssetCleanup(t *testing.T) {
	env := newTestEnv(t, nil)

	// 1. Empty payload -> 400
	recEmpty := env.do(http.MethodPost, "/api/push", strings.NewReader(`{}`), "application/json", nil)
	if recEmpty.Code != http.StatusBadRequest {
		t.Fatalf("expected 400 on empty payload, got %d", recEmpty.Code)
	}

	// 2. JSON push with URL + text
	recJSON := env.do(http.MethodPost, "/api/push",
		strings.NewReader(`{"text":"Great paper","url":"https://example.com/p","source_app":"android"}`),
		"application/json", nil)
	if recJSON.Code != http.StatusOK {
		t.Fatalf("v1 json push failed: %d %s", recJSON.Code, recJSON.Body.String())
	}
	jBody := decodeJSONMap(t, recJSON.Body.Bytes())
	id1, _ := jBody["id"].(string)
	if id1 == "" || jBody["kind"] != "link" || jBody["image_r2_key"] != nil {
		t.Fatalf("unexpected v1 json push response: %v", jBody)
	}

	// 3. Multipart push with PNG image
	var mpBuf bytes.Buffer
	mw := multipart.NewWriter(&mpBuf)
	_ = mw.WriteField("text", "Screenshot capture")
	_ = mw.WriteField("source_app", "android")
	partHdr := make(textproto.MIMEHeader)
	partHdr.Set("Content-Disposition", `form-data; name="image"; filename="shot.png"`)
	partHdr.Set("Content-Type", "image/png")
	pw, err := mw.CreatePart(partHdr)
	if err != nil {
		t.Fatalf("CreatePart: %v", err)
	}
	_, _ = pw.Write(samplePNG)
	_ = mw.Close()

	recMP := env.do(http.MethodPost, "/api/push", &mpBuf, mw.FormDataContentType(), nil)
	if recMP.Code != http.StatusOK {
		t.Fatalf("v1 multipart push failed: %d %s", recMP.Code, recMP.Body.String())
	}
	mpBody := decodeJSONMap(t, recMP.Body.Bytes())
	id2, _ := mpBody["id"].(string)
	imgKey, _ := mpBody["image_r2_key"].(string)
	if id2 == "" || mpBody["kind"] != "image" || !strings.HasSuffix(imgKey, ".png") {
		t.Fatalf("unexpected multipart push response: %v", mpBody)
	}

	// 4. Unsupported MIME -> 400
	var badBuf bytes.Buffer
	bmw := multipart.NewWriter(&badBuf)
	badHdr := make(textproto.MIMEHeader)
	badHdr.Set("Content-Disposition", `form-data; name="image"; filename="pic.heic"`)
	badHdr.Set("Content-Type", "image/heic")
	bpw, _ := bmw.CreatePart(badHdr)
	_, _ = bpw.Write([]byte("fake-heic"))
	_ = bmw.Close()
	recBad := env.do(http.MethodPost, "/api/push", &badBuf, bmw.FormDataContentType(), nil)
	if recBad.Code != http.StatusBadRequest {
		t.Fatalf("expected 400 for image/heic, got %d (%s)", recBad.Code, recBad.Body.String())
	}

	// 5. Pull with ?limit=1
	recPull1 := env.do(http.MethodGet, "/api/pull?limit=1", nil, "", nil)
	if recPull1.Code != http.StatusOK {
		t.Fatalf("pull?limit=1 failed: %d", recPull1.Code)
	}
	pull1 := decodeJSONMap(t, recPull1.Body.Bytes())
	if pull1["count"] != float64(1) {
		t.Fatalf("expected count=1 with limit=1, got %v", pull1["count"])
	}

	// 6. Asset fetch returns exact PNG bytes & Content-Type
	recAsset := env.do(http.MethodGet, "/api/asset/"+imgKey, nil, "", nil)
	if recAsset.Code != http.StatusOK {
		t.Fatalf("GET /api/asset failed: %d (%s)", recAsset.Code, recAsset.Body.String())
	}
	if recAsset.Header().Get("Content-Type") != "image/png" {
		t.Fatalf("expected Content-Type image/png, got %q", recAsset.Header().Get("Content-Type"))
	}
	if !bytes.Equal(recAsset.Body.Bytes(), samplePNG) {
		t.Fatal("asset bytes mismatch")
	}

	// 7. Path traversal & invalid key rejection on /api/asset/{key}
	for _, badKey := range []string{"foo..bar.png", ".hidden.png", "..%5Cindex.json", "bad$key.png"} {
		recBadKey := env.do(http.MethodGet, "/api/asset/"+badKey, nil, "", nil)
		if recBadKey.Code != http.StatusBadRequest {
			t.Fatalf("expected 400 for invalid key %q, got %d (%s)", badKey, recBadKey.Code, recBadKey.Body.String())
		}
	}
	recTrav := env.do(http.MethodGet, "/api/asset/..%2Fmeta%2Findex.json", nil, "", nil)
	if recTrav.Code == http.StatusOK || strings.Contains(recTrav.Body.String(), "version") {
		t.Fatalf("path traversal must never serve internal files: status=%d body=%s", recTrav.Code, recTrav.Body.String())
	}

	// 8. Ack removes inbox items AND physically deletes orphan asset file from disk
	assetDiskPath := filepath.Join(env.cfg.DataDir, "assets", imgKey)
	if _, err := os.Stat(assetDiskPath); err != nil {
		t.Fatalf("expected asset file to exist on disk before ack: %v", err)
	}

	ackPayload, _ := json.Marshal(map[string]any{"ids": []string{id1, id2}})
	recAck := env.do(http.MethodPost, "/api/ack", bytes.NewReader(ackPayload), "application/json", nil)
	if recAck.Code != http.StatusOK {
		t.Fatalf("v1 ack failed: %d (%s)", recAck.Code, recAck.Body.String())
	}
	ackBody := decodeJSONMap(t, recAck.Body.Bytes())
	if ackBody["acked"] != float64(2) {
		t.Fatalf("expected acked=2, got %v", ackBody["acked"])
	}
	if _, err := os.Stat(assetDiskPath); !os.IsNotExist(err) {
		t.Fatalf("expected orphan asset file %s to be physically deleted after ack, stat err=%v", assetDiskPath, err)
	}

	recPullAfter := env.do(http.MethodGet, "/api/pull", nil, "", nil)
	pullAfter := decodeJSONMap(t, recPullAfter.Body.Bytes())
	if pullAfter["count"] != float64(0) {
		t.Fatalf("expected 0 pending items after ack, got %v", pullAfter["count"])
	}
}

func TestV1SyncSnapshotFeedAndSchedule(t *testing.T) {
	env := newTestEnv(t, nil)

	thumbB64 := "data:image/png;base64," + base64.StdEncoding.EncodeToString(samplePNG)
	snapReq := map[string]any{
		"cards": []map[string]any{
			{
				"record_id":     "rec-old",
				"platform":      "zhihu",
				"category":      "AI 与工程",
				"title":         "Older Card",
				"one_liner":     "Summary 1",
				"density_score": 82,
				"updated_at":    "2026-12-09T10:00:00Z",
			},
			{
				"record_id":     "rec-new",
				"platform":      "bilibili",
				"category":      "科研与论文",
				"title":         "Newer Card",
				"one_liner":     "Summary 2",
				"density_score": 95,
				"thumb_base64":  thumbB64,
				"source_url":    "https://example.com/new",
				"updated_at":    "2026-12-10T11:00:00Z",
			},
		},
		"schedules": []map[string]any{
			{
				"id":       "sch-2",
				"title":    "Later Event",
				"kind":     "event",
				"start_at": "2026-12-12T10:00:00",
			},
			{
				"id":       "sch-1",
				"title":    "Earlier Prep",
				"kind":     "prep_task",
				"start_at": "2026-12-11T09:00:00",
			},
		},
	}
	raw, _ := json.Marshal(snapReq)
	recSnap := env.do(http.MethodPost, "/api/sync/snapshot", bytes.NewReader(raw), "application/json", nil)
	if recSnap.Code != http.StatusOK {
		t.Fatalf("sync/snapshot failed: %d %s", recSnap.Code, recSnap.Body.String())
	}
	snapResp := decodeJSONMap(t, recSnap.Body.Bytes())
	if snapResp["cards"] != float64(2) || snapResp["schedules"] != float64(2) {
		t.Fatalf("unexpected sync response: %v", snapResp)
	}

	// GET /api/mobile/feed -> sorted DESC by updated_at
	recFeed := env.do(http.MethodGet, "/api/mobile/feed", nil, "", nil)
	if recFeed.Code != http.StatusOK {
		t.Fatalf("mobile/feed failed: %d", recFeed.Code)
	}
	feedBody := decodeJSONMap(t, recFeed.Body.Bytes())
	items, ok := feedBody["items"].([]any)
	if !ok || len(items) != 2 {
		t.Fatalf("expected 2 feed items, got %v", feedBody["items"])
	}
	firstCard := items[0].(map[string]any)
	if firstCard["record_id"] != "rec-new" {
		t.Fatalf("expected newest card first, got %v", firstCard["record_id"])
	}
	thumbURL, _ := firstCard["thumb_url"].(string)
	if thumbURL != "/api/asset/thumb_rec-new.png" {
		t.Fatalf("unexpected thumb_url: %q", thumbURL)
	}
	recThumb := env.do(http.MethodGet, thumbURL, nil, "", nil)
	if recThumb.Code != http.StatusOK || !bytes.Equal(recThumb.Body.Bytes(), samplePNG) {
		t.Fatalf("expected valid thumbnail asset at %s, got status=%d", thumbURL, recThumb.Code)
	}

	// GET /api/mobile/schedule -> sorted ASC by start_at
	recSched := env.do(http.MethodGet, "/api/mobile/schedule", nil, "", nil)
	if recSched.Code != http.StatusOK {
		t.Fatalf("mobile/schedule failed: %d", recSched.Code)
	}
	schedBody := decodeJSONMap(t, recSched.Body.Bytes())
	sItems := schedBody["items"].([]any)
	if len(sItems) != 2 {
		t.Fatalf("expected 2 schedules, got %d", len(sItems))
	}
	firstSched := sItems[0].(map[string]any)
	if firstSched["id"] != "sch-1" || firstSched["kind"] != "prep_task" {
		t.Fatalf("expected sch-1 first, got %v", firstSched)
	}
}

func TestRequireE2EEBlocksV1PlaintextPush(t *testing.T) {
	env := newTestEnv(t, func(cfg *config.Config) {
		cfg.RequireE2EE = true
	})

	recHealth := env.do(http.MethodGet, "/api/health", nil, "", nil)
	hBody := decodeJSONMap(t, recHealth.Body.Bytes())
	if hBody["require_e2ee"] != true {
		t.Fatalf("expected require_e2ee=true in health, got %v", hBody)
	}

	// Plaintext V1 JSON push must be rejected with 403 Forbidden.
	recPush := env.do(http.MethodPost, "/api/push",
		strings.NewReader(`{"text":"plaintext secret"}`), "application/json", nil)
	if recPush.Code != http.StatusForbidden {
		t.Fatalf("expected 403 Forbidden when ZHISHU_REQUIRE_E2EE=true, got %d (%s)", recPush.Code, recPush.Body.String())
	}
	pBody := decodeJSONMap(t, recPush.Body.Bytes())
	if pBody["error"] != "e2ee_required" {
		t.Fatalf("expected error=e2ee_required, got %v", pBody["error"])
	}

	// E2EE push must still succeed.
	e2eePayload := map[string]any{
		"schema_version": 1,
		"capture_id":     "cap-e2ee-only",
		"enc":            "aes-256-gcm",
		"kdf":            "pairing-v1",
		"key_id":         "k1",
		"nonce":          "MTIzNDU2Nzg5MDEy",
		"aad":            "protocol=1|schema=1|dev1|cap-e2ee-only",
		"ciphertext":     "ZW5jcnlwdGVkLWRhdGE=",
	}
	raw, _ := json.Marshal(e2eePayload)
	recE2EE := env.do(http.MethodPost, "/api/v1/e2ee/push", bytes.NewReader(raw), "application/json", nil)
	if recE2EE.Code != http.StatusOK {
		t.Fatalf("expected E2EE push to succeed, got %d (%s)", recE2EE.Code, recE2EE.Body.String())
	}
}

func TestE2EEEnvelopeValidationAndTTLClamping(t *testing.T) {
	env := newTestEnv(t, func(cfg *config.Config) {
		cfg.MaxTTL = 48 * time.Hour
		cfg.DefaultTTL = 24 * time.Hour
	})

	invalidCases := []struct {
		name       string
		payload    map[string]any
		wantStatus int
	}{
		{
			name: "enc_none_forbidden",
			payload: map[string]any{
				"schema_version": 1,
				"enc":            "none",
				"nonce":          "abc",
				"aad":            "aad",
				"ciphertext":     "ct",
			},
			wantStatus: http.StatusForbidden,
		},
		{
			name: "unsupported_schema",
			payload: map[string]any{
				"schema_version": 2,
				"enc":            "aes-256-gcm",
				"nonce":          "abc",
				"aad":            "aad",
				"ciphertext":     "ct",
			},
			wantStatus: http.StatusBadRequest,
		},
		{
			name: "unsupported_enc",
			payload: map[string]any{
				"schema_version": 1,
				"enc":            "rc4",
				"nonce":          "abc",
				"aad":            "aad",
				"ciphertext":     "ct",
			},
			wantStatus: http.StatusBadRequest,
		},
		{
			name: "missing_nonce",
			payload: map[string]any{
				"schema_version": 1,
				"enc":            "aes-256-gcm",
				"nonce":          "",
				"aad":            "aad",
				"ciphertext":     "ct",
			},
			wantStatus: http.StatusBadRequest,
		},
		{
			name: "missing_aad",
			payload: map[string]any{
				"schema_version": 1,
				"enc":            "aes-256-gcm",
				"nonce":          "abc",
				"aad":            "",
				"ciphertext":     "ct",
			},
			wantStatus: http.StatusBadRequest,
		},
		{
			name: "empty_ciphertext_and_no_blob",
			payload: map[string]any{
				"schema_version": 1,
				"enc":            "aes-256-gcm",
				"nonce":          "abc",
				"aad":            "aad",
				"ciphertext":     "",
			},
			wantStatus: http.StatusBadRequest,
		},
		{
			name: "already_expired",
			payload: map[string]any{
				"schema_version": 1,
				"enc":            "aes-256-gcm",
				"nonce":          "abc",
				"aad":            "aad",
				"ciphertext":     "ct",
				"expires_at":     env.now().Add(-1 * time.Minute).Format(time.RFC3339),
			},
			wantStatus: http.StatusBadRequest,
		},
	}

	for _, tc := range invalidCases {
		t.Run(tc.name, func(t *testing.T) {
			raw, _ := json.Marshal(tc.payload)
			rec := env.do(http.MethodPost, "/api/v1/e2ee/push", bytes.NewReader(raw), "application/json", nil)
			if rec.Code != tc.wantStatus {
				t.Fatalf("case %s: want %d, got %d (%s)", tc.name, tc.wantStatus, rec.Code, rec.Body.String())
			}
		})
	}

	// TTL exceeding MaxTTL (48h) must be clamped to now + 48h.
	farFuture := env.now().Add(30 * 24 * time.Hour).Format(time.RFC3339)
	clampReq := map[string]any{
		"schema_version": 1,
		"capture_id":     "cap-ttl-clamp",
		"expires_at":     farFuture,
		"enc":            "aes-256-gcm",
		"kdf":            "pairing-v1",
		"key_id":         "fp-01",
		"nonce":          "MTIzNDU2Nzg5MDEy",
		"aad":            "protocol=1|schema=1|dev|cap-ttl-clamp",
		"ciphertext":     "Y2lwaGVydGV4dA==",
	}
	raw, _ := json.Marshal(clampReq)
	rec := env.do(http.MethodPost, "/api/v1/e2ee/push", bytes.NewReader(raw), "application/json", nil)
	if rec.Code != http.StatusOK {
		t.Fatalf("expected 200 on clamped E2EE push, got %d (%s)", rec.Code, rec.Body.String())
	}
	resp := decodeJSONMap(t, rec.Body.Bytes())
	if resp["ttl_clamped"] != true {
		t.Fatalf("expected ttl_clamped=true, got %v", resp["ttl_clamped"])
	}
	gotExp, err := time.Parse(time.RFC3339Nano, resp["expires_at"].(string))
	if err != nil {
		t.Fatalf("parse expires_at: %v", err)
	}
	wantExp := env.now().Add(48 * time.Hour)
	if !gotExp.Equal(wantExp) {
		t.Fatalf("expected clamped expires_at=%s, got %s", wantExp, gotExp)
	}
}

func TestE2EEMultipartBlobRoundTripAndPhysicalAckDelete(t *testing.T) {
	env := newTestEnv(t, nil)

	// Encrypt real metadata + binary blob with AES-256-GCM.
	key := make([]byte, 32)
	_, _ = rand.Read(key)
	aad := []byte("protocol=1|schema=1|dev-android|cap-blob-1")
	nonceB64, ctB64 := encryptAES256GCM(t, key, []byte(`{"kind":"image","text":"private"}`), aad)

	// Encrypt a separate binary blob payload.
	blobNonceB64, blobCTB64 := encryptAES256GCM(t, key, samplePNG, aad)
	encryptedBlobBytes, _ := base64.StdEncoding.DecodeString(blobCTB64)

	envelope := map[string]any{
		"schema_version": 1,
		"capture_id":     "cap-blob-1",
		"created_at":     env.now().Format(time.RFC3339),
		"expires_at":     env.now().Add(6 * time.Hour).Format(time.RFC3339),
		"enc":            "aes-256-gcm",
		"kdf":            "pairing-v1",
		"key_id":         "key-fp-99",
		"nonce":          nonceB64,
		"aad":            string(aad),
		"ciphertext":     ctB64,
	}
	envJSON, _ := json.Marshal(envelope)

	var mpBuf bytes.Buffer
	mw := multipart.NewWriter(&mpBuf)
	_ = mw.WriteField("envelope", string(envJSON))
	bw, err := mw.CreateFormFile("blob", "encrypted.bin")
	if err != nil {
		t.Fatalf("CreateFormFile: %v", err)
	}
	_, _ = bw.Write(encryptedBlobBytes)
	_ = mw.Close()

	recPush := env.do(http.MethodPost, "/api/v1/e2ee/push", &mpBuf, mw.FormDataContentType(), map[string]string{
		"X-Device-Id": "dev-android",
	})
	if recPush.Code != http.StatusOK {
		t.Fatalf("multipart e2ee push failed: %d (%s)", recPush.Code, recPush.Body.String())
	}
	pushResp := decodeJSONMap(t, recPush.Body.Bytes())
	if pushResp["has_blob"] != true || pushResp["blob_url"] != "/api/v1/e2ee/blob/cap-blob-1" {
		t.Fatalf("unexpected e2ee push response: %v", pushResp)
	}

	// Pull E2EE queue
	recPull := env.do(http.MethodGet, "/api/v1/e2ee/pull?limit=10", nil, "", nil)
	if recPull.Code != http.StatusOK {
		t.Fatalf("e2ee pull failed: %d", recPull.Code)
	}
	pullResp := decodeJSONMap(t, recPull.Body.Bytes())
	if pullResp["count"] != float64(1) {
		t.Fatalf("expected 1 e2ee item, got %v", pullResp["count"])
	}

	// Download encrypted binary blob
	recBlob := env.do(http.MethodGet, "/api/v1/e2ee/blob/cap-blob-1", nil, "", nil)
	if recBlob.Code != http.StatusOK {
		t.Fatalf("e2ee blob download failed: %d (%s)", recBlob.Code, recBlob.Body.String())
	}
	if recBlob.Header().Get("Content-Type") != "application/octet-stream" {
		t.Fatalf("expected application/octet-stream, got %q", recBlob.Header().Get("Content-Type"))
	}
	if !bytes.Equal(recBlob.Body.Bytes(), encryptedBlobBytes) {
		t.Fatal("downloaded encrypted blob bytes mismatch")
	}

	// Verify client-side AES-256-GCM decryption of downloaded blob recovers original bytes.
	block, err := aes.NewCipher(key)
	if err != nil {
		t.Fatalf("aes.NewCipher: %v", err)
	}
	gcm, err := cipher.NewGCM(block)
	if err != nil {
		t.Fatalf("cipher.NewGCM: %v", err)
	}
	blobNonce, _ := base64.StdEncoding.DecodeString(blobNonceB64)
	plainBlob, err := gcm.Open(nil, blobNonce, recBlob.Body.Bytes(), aad)
	if err != nil {
		t.Fatalf("client-side AES-256-GCM decrypt failed: %v", err)
	}
	if !bytes.Equal(plainBlob, samplePNG) {
		t.Fatal("decrypted blob does not match original samplePNG")
	}

	// Verify files exist on disk before ack
	envDiskPath := filepath.Join(env.cfg.DataDir, "e2ee", "cap-blob-1.json")
	blobDiskPath := filepath.Join(env.cfg.DataDir, "e2ee", "cap-blob-1.blob")
	if _, err := os.Stat(envDiskPath); err != nil {
		t.Fatalf("expected envelope file on disk: %v", err)
	}
	if _, err := os.Stat(blobDiskPath); err != nil {
		t.Fatalf("expected blob file on disk: %v", err)
	}

	// Ack -> physical os.Remove of BOTH envelope & blob + quota freed to 0
	recAck := env.do(http.MethodPost, "/api/v1/e2ee/ack",
		strings.NewReader(`{"ids":["cap-blob-1"]}`), "application/json", nil)
	if recAck.Code != http.StatusOK {
		t.Fatalf("e2ee ack failed: %d (%s)", recAck.Code, recAck.Body.String())
	}
	ackResp := decodeJSONMap(t, recAck.Body.Bytes())
	if ackResp["acked"] != float64(1) || ackResp["used_bytes"] != float64(0) {
		t.Fatalf("unexpected e2ee ack response: %v", ackResp)
	}
	if _, err := os.Stat(envDiskPath); !os.IsNotExist(err) {
		t.Fatalf("envelope file was not physically deleted: %v", err)
	}
	if _, err := os.Stat(blobDiskPath); !os.IsNotExist(err) {
		t.Fatalf("blob file was not physically deleted: %v", err)
	}
}

func TestE2EETTLExpiryReturns410GoneAndDeletesFiles(t *testing.T) {
	env := newTestEnv(t, nil)

	uploadWithTTL := func(id string, ttl time.Duration) {
		t.Helper()
		envelope := map[string]any{
			"schema_version": 1,
			"capture_id":     id,
			"created_at":     env.now().Format(time.RFC3339),
			"expires_at":     env.now().Add(ttl).Format(time.RFC3339),
			"enc":            "aes-256-gcm",
			"kdf":            "pairing-v1",
			"key_id":         "k1",
			"nonce":          "MTIzNDU2Nzg5MDEy",
			"aad":            "protocol=1|schema=1|" + id,
			"ciphertext":     "ZW5jcnlwdGVk",
		}
		envJSON, _ := json.Marshal(envelope)
		var buf bytes.Buffer
		mw := multipart.NewWriter(&buf)
		_ = mw.WriteField("envelope", string(envJSON))
		bw, _ := mw.CreateFormFile("blob", "cipher.bin")
		_, _ = bw.Write([]byte("encrypted-binary-blob-bytes"))
		_ = mw.Close()

		rec := env.do(http.MethodPost, "/api/v1/e2ee/push", &buf, mw.FormDataContentType(), nil)
		if rec.Code != http.StatusOK {
			t.Fatalf("upload %s failed: %d (%s)", id, rec.Code, rec.Body.String())
		}
	}

	uploadWithTTL("cap-lazy-expire", 1*time.Hour)
	uploadWithTTL("cap-sweeper-expire", 1*time.Hour)

	// Advance clock past TTL.
	env.advance(2 * time.Hour)

	// Case A: Direct read of expired blob -> immediately deletes files + returns 410 Gone.
	recLazy := env.do(http.MethodGet, "/api/v1/e2ee/blob/cap-lazy-expire", nil, "", nil)
	if recLazy.Code != http.StatusGone {
		t.Fatalf("expected 410 Gone for expired blob, got %d (%s)", recLazy.Code, recLazy.Body.String())
	}
	for _, ext := range []string{".json", ".blob"} {
		p := filepath.Join(env.cfg.DataDir, "e2ee", "cap-lazy-expire"+ext)
		if _, err := os.Stat(p); !os.IsNotExist(err) {
			t.Fatalf("expected expired file %s to be physically removed on read, err=%v", p, err)
		}
	}

	// Case B: Background sweeper removes remaining expired item physically.
	removed := env.st.SweepExpired()
	if removed != 1 {
		t.Fatalf("expected sweeper to remove 1 expired item, removed=%d", removed)
	}
	for _, ext := range []string{".json", ".blob"} {
		p := filepath.Join(env.cfg.DataDir, "e2ee", "cap-sweeper-expire"+ext)
		if _, err := os.Stat(p); !os.IsNotExist(err) {
			t.Fatalf("expected swept file %s to be physically removed, err=%v", p, err)
		}
	}

	// After sweep, blob endpoint STILL returns 410 Gone and pull returns 0 items.
	recSwept := env.do(http.MethodGet, "/api/v1/e2ee/blob/cap-sweeper-expire", nil, "", nil)
	if recSwept.Code != http.StatusGone {
		t.Fatalf("expected 410 Gone after sweep, got %d", recSwept.Code)
	}
	recPull := env.do(http.MethodGet, "/api/v1/e2ee/pull", nil, "", nil)
	pullBody := decodeJSONMap(t, recPull.Body.Bytes())
	if pullBody["count"] != float64(0) {
		t.Fatalf("expected 0 active e2ee items after expiry, got %v", pullBody["count"])
	}
	used, _ := env.st.Usage()
	if used != 0 {
		t.Fatalf("expected storage usage 0 after all expired items purged, got %d", used)
	}
}

func TestStorageQuotaEnforcementReturns507(t *testing.T) {
	env := newTestEnv(t, func(cfg *config.Config) {
		cfg.MaxStorageBytes = 8 * 1024 // 8 KiB tight quota
	})

	makeMultipart := func(id string, blobSize int) (*bytes.Buffer, string) {
		envelope := map[string]any{
			"schema_version": 1,
			"capture_id":     id,
			"enc":            "aes-256-gcm",
			"nonce":          "MTIzNDU2Nzg5MDEy",
			"aad":            "protocol=1|" + id,
			"ciphertext":     "Y3Q=",
		}
		envJSON, _ := json.Marshal(envelope)
		var buf bytes.Buffer
		mw := multipart.NewWriter(&buf)
		_ = mw.WriteField("envelope", string(envJSON))
		bw, _ := mw.CreateFormFile("blob", "data.bin")
		_, _ = bw.Write(bytes.Repeat([]byte{0xab}, blobSize))
		_ = mw.Close()
		return &buf, mw.FormDataContentType()
	}

	// 5 KiB blob fits inside 8 KiB quota.
	b1, ct1 := makeMultipart("quota-1", 5*1024)
	rec1 := env.do(http.MethodPost, "/api/v1/e2ee/push", b1, ct1, nil)
	if rec1.Code != http.StatusOK {
		t.Fatalf("expected first 5KiB push to succeed, got %d (%s)", rec1.Code, rec1.Body.String())
	}

	// Second 5 KiB blob exceeds 8 KiB quota -> 507 Insufficient Storage.
	b2, ct2 := makeMultipart("quota-2", 5*1024)
	rec2 := env.do(http.MethodPost, "/api/v1/e2ee/push", b2, ct2, nil)
	if rec2.Code != http.StatusInsufficientStorage {
		t.Fatalf("expected 507 Insufficient Storage, got %d (%s)", rec2.Code, rec2.Body.String())
	}
	errBody := decodeJSONMap(t, rec2.Body.Bytes())
	if errBody["error"] != "insufficient_storage" {
		t.Fatalf("expected error=insufficient_storage, got %v", errBody["error"])
	}

	// Ack first item -> quota reclaimed -> second upload now succeeds!
	recAck := env.do(http.MethodPost, "/api/v1/e2ee/ack",
		strings.NewReader(`{"ids":["quota-1"]}`), "application/json", nil)
	if recAck.Code != http.StatusOK {
		t.Fatalf("ack failed: %d", recAck.Code)
	}

	b3, ct3 := makeMultipart("quota-2", 5*1024)
	rec3 := env.do(http.MethodPost, "/api/v1/e2ee/push", b3, ct3, nil)
	if rec3.Code != http.StatusOK {
		t.Fatalf("expected push after ack to succeed, got %d (%s)", rec3.Code, rec3.Body.String())
	}
}

func TestConcurrentPushPullAckRaceSafe(t *testing.T) {
	env := newTestEnv(t, nil)

	const workers = 16
	var wg sync.WaitGroup
	errCh := make(chan error, workers*4)

	for i := 0; i < workers; i++ {
		workerID := i
		wg.Add(1)
		go func() {
			defer wg.Done()
			capID := fmt.Sprintf("race-cap-%02d", workerID)
			payload := map[string]any{
				"schema_version": 1,
				"capture_id":     capID,
				"enc":            "aes-256-gcm",
				"kdf":            "pairing-v1",
				"key_id":         "race-k",
				"nonce":          "MTIzNDU2Nzg5MDEy",
				"aad":            "protocol=1|" + capID,
				"ciphertext":     base64.StdEncoding.EncodeToString([]byte("secret-payload-" + capID)),
			}
			envJSON, _ := json.Marshal(payload)

			var buf bytes.Buffer
			mw := multipart.NewWriter(&buf)
			_ = mw.WriteField("envelope", string(envJSON))
			bw, _ := mw.CreateFormFile("blob", "b.bin")
			_, _ = bw.Write([]byte("cipher-blob-" + capID))
			_ = mw.Close()

			recPush := env.do(http.MethodPost, "/api/v1/e2ee/push", &buf, mw.FormDataContentType(), map[string]string{
				"X-Device-Id": fmt.Sprintf("dev-%02d", workerID),
			})
			if recPush.Code != http.StatusOK {
				errCh <- fmt.Errorf("worker %d push status=%d body=%s", workerID, recPush.Code, recPush.Body.String())
				return
			}

			recPull := env.do(http.MethodGet, "/api/v1/e2ee/pull?limit=20", nil, "", nil)
			if recPull.Code != http.StatusOK {
				errCh <- fmt.Errorf("worker %d pull status=%d", workerID, recPull.Code)
				return
			}

			recBlob := env.do(http.MethodGet, "/api/v1/e2ee/blob/"+capID, nil, "", nil)
			if recBlob.Code != http.StatusOK {
				errCh <- fmt.Errorf("worker %d blob status=%d", workerID, recBlob.Code)
				return
			}

			// Interleave sweeper calls concurrently.
			_ = env.st.SweepExpired()

			ackRaw, _ := json.Marshal(map[string]any{"ids": []string{capID}})
			recAck := env.do(http.MethodPost, "/api/v1/e2ee/ack", bytes.NewReader(ackRaw), "application/json", nil)
			if recAck.Code != http.StatusOK {
				errCh <- fmt.Errorf("worker %d ack status=%d", workerID, recAck.Code)
				return
			}
		}()
	}

	wg.Wait()
	close(errCh)
	for err := range errCh {
		t.Error(err)
	}

	used, _ := env.st.Usage()
	if used != 0 {
		t.Fatalf("expected 0 used bytes after all concurrent items acked, got %d", used)
	}
}
