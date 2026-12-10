package store

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"net/url"
	"os"
	"path/filepath"
	"regexp"
	"sort"
	"strings"
	"sync"
	"time"
)

var (
	// ErrNotFound indicates the requested object or blob does not exist.
	ErrNotFound = errors.New("not found")
	// ErrExpired indicates an E2EE record or blob has passed its TTL and been purged.
	ErrExpired = errors.New("expired")
	// ErrStorageFull indicates the configured disk quota (ZHISHU_MAX_STORAGE_MB) would be exceeded.
	ErrStorageFull = errors.New("insufficient storage")
	// ErrInvalidKey indicates a malformed or path-traversal key/id.
	ErrInvalidKey = errors.New("invalid key")
)

const (
	indexVersion          = 1
	maxExpiredTombstones  = 10000
	expiredTombstoneTTL   = 24 * time.Hour
	dirPerm               = 0o700
	filePerm              = 0o600
)

var safeKeyRe = regexp.MustCompile(`^[a-zA-Z0-9][a-zA-Z0-9._-]{0,127}$`)

// IsSafeKey validates asset keys and E2EE capture IDs against traversal and injection.
func IsSafeKey(key string) bool {
	if !safeKeyRe.MatchString(key) {
		return false
	}
	if strings.Contains(key, "..") {
		return false
	}
	return true
}

// Options configures a filesystem-backed Store.
type Options struct {
	DataDir         string
	MaxStorageBytes int64
	MaxTTL          time.Duration
	DefaultTTL      time.Duration
}

// InboxItem represents a V1 relay_inbox record.
type InboxItem struct {
	ID          string    `json:"id"`
	Kind        string    `json:"kind"`
	PayloadText string    `json:"payload_text"`
	ImageR2Key  *string   `json:"image_r2_key"`
	SourceApp   string    `json:"source_app"`
	Status      string    `json:"status"`
	CreatedAt   string    `json:"created_at"`
	ExpiresAt   time.Time `json:"expires_at"`
}

// InboxPullItem is the wire representation returned by GET /api/pull.
type InboxPullItem struct {
	ID          string  `json:"id"`
	Kind        string  `json:"kind"`
	PayloadText string  `json:"payload_text"`
	ImageR2Key  *string `json:"image_r2_key"`
	SourceApp   string  `json:"source_app"`
	Status      string  `json:"status"`
	CreatedAt   string  `json:"created_at"`
	ImageURL    *string `json:"image_url"`
}

// MobileCard represents a V1 mobile_cards snapshot record.
type MobileCard struct {
	RecordID     string  `json:"record_id"`
	Platform     string  `json:"platform"`
	SourceSub    string  `json:"source_sub"`
	Category     string  `json:"category"`
	Title        string  `json:"title"`
	OneLiner     string  `json:"one_liner"`
	DensityScore int     `json:"density_score"`
	ThumbR2Key   string  `json:"thumb_r2_key"`
	SourceURL    string  `json:"source_url"`
	UpdatedAt    string  `json:"updated_at"`
	ThumbURL     *string `json:"thumb_url"`
}

// SnapshotCardInput carries a MobileCard along with optional decoded thumbnail bytes.
type SnapshotCardInput struct {
	Card      MobileCard
	ThumbData []byte
	ThumbMIME string
}

// MobileSchedule represents a V1 mobile_schedules snapshot record.
type MobileSchedule struct {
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

// AssetMeta tracks an asset stored under assets/.
type AssetMeta struct {
	Key  string `json:"key"`
	MIME string `json:"mime"`
	Size int64  `json:"size"`
}

// E2EEEnvelope matches §7.3 of the Zhishu architecture specification.
type E2EEEnvelope struct {
	SchemaVersion int    `json:"schema_version"`
	CaptureID     string `json:"capture_id"`
	CreatedAt     string `json:"created_at"`
	ExpiresAt     string `json:"expires_at"`
	Enc           string `json:"enc"`
	KDF           string `json:"kdf"`
	KeyID         string `json:"key_id"`
	Nonce         string `json:"nonce"`
	AAD           string `json:"aad"`
	Ciphertext    string `json:"ciphertext"`
}

// E2EEMeta stores non-sensitive routing and TTL metadata for an encrypted item.
type E2EEMeta struct {
	ID          string    `json:"id"`
	DeviceID    string    `json:"device_id,omitempty"`
	CreatedAt   time.Time `json:"created_at"`
	ExpiresAt   time.Time `json:"expires_at"`
	EnvelopeLen int64     `json:"envelope_len"`
	HasBlob     bool      `json:"has_blob"`
	BlobLen     int64     `json:"blob_len"`
}

// E2EEPullItem is the wire representation returned by GET /api/v1/e2ee/pull.
type E2EEPullItem struct {
	ID            string  `json:"id"`
	SchemaVersion int     `json:"schema_version"`
	CaptureID     string  `json:"capture_id"`
	DeviceID      string  `json:"device_id,omitempty"`
	CreatedAt     string  `json:"created_at"`
	ExpiresAt     string  `json:"expires_at"`
	Enc           string  `json:"enc"`
	KDF           string  `json:"kdf"`
	KeyID         string  `json:"key_id"`
	Nonce         string  `json:"nonce"`
	AAD           string  `json:"aad"`
	Ciphertext    string  `json:"ciphertext"`
	HasBlob       bool    `json:"has_blob"`
	BlobSize      int64   `json:"blob_size"`
	BlobURL       *string `json:"blob_url"`
}

type diskIndex struct {
	Version     int                        `json:"version"`
	Inbox       map[string]*InboxItem      `json:"inbox"`
	Cards       map[string]*MobileCard     `json:"cards"`
	Schedules   map[string]*MobileSchedule `json:"schedules"`
	Assets      map[string]*AssetMeta      `json:"assets"`
	E2EE        map[string]*E2EEMeta       `json:"e2ee"`
	ExpiredE2EE map[string]time.Time       `json:"expired_e2ee"`
}

// Store is a concurrency-safe, pure-filesystem storage engine with strict disk quota
// enforcement and physical TTL cleanup.
type Store struct {
	mu              sync.RWMutex
	dataDir         string
	metaDir         string
	assetsDir       string
	e2eeDir         string
	indexPath       string
	maxStorageBytes int64
	maxTTL          time.Duration
	defaultTTL      time.Duration
	now             func() time.Time

	usedBytes   int64
	inbox       map[string]*InboxItem
	cards       map[string]*MobileCard
	schedules   map[string]*MobileSchedule
	assets      map[string]*AssetMeta
	e2ee        map[string]*E2EEMeta
	expiredE2EE map[string]time.Time

	wg sync.WaitGroup
}

// Open initializes the directory layout, loads and reconciles metadata with disk,
// removes any orphan or already-expired files, and returns a ready Store.
func Open(opts Options) (*Store, error) {
	if strings.TrimSpace(opts.DataDir) == "" {
		return nil, errors.New("store: DataDir is required")
	}
	if opts.MaxStorageBytes <= 0 {
		return nil, errors.New("store: MaxStorageBytes must be > 0")
	}
	if opts.MaxTTL <= 0 {
		opts.MaxTTL = 168 * time.Hour
	}
	if opts.DefaultTTL <= 0 || opts.DefaultTTL > opts.MaxTTL {
		opts.DefaultTTL = opts.MaxTTL
	}

	absDir, err := filepath.Abs(opts.DataDir)
	if err != nil {
		return nil, fmt.Errorf("store: resolve data dir: %w", err)
	}

	s := &Store{
		dataDir:         absDir,
		metaDir:         filepath.Join(absDir, "meta"),
		assetsDir:       filepath.Join(absDir, "assets"),
		e2eeDir:         filepath.Join(absDir, "e2ee"),
		indexPath:       filepath.Join(absDir, "meta", "index.json"),
		maxStorageBytes: opts.MaxStorageBytes,
		maxTTL:          opts.MaxTTL,
		defaultTTL:      opts.DefaultTTL,
		now:             time.Now,
		inbox:           make(map[string]*InboxItem),
		cards:           make(map[string]*MobileCard),
		schedules:       make(map[string]*MobileSchedule),
		assets:          make(map[string]*AssetMeta),
		e2ee:            make(map[string]*E2EEMeta),
		expiredE2EE:     make(map[string]time.Time),
	}

	for _, dir := range []string{s.dataDir, s.metaDir, s.assetsDir, s.e2eeDir} {
		if err := os.MkdirAll(dir, dirPerm); err != nil {
			return nil, fmt.Errorf("store: mkdir %s: %w", dir, err)
		}
	}

	if err := s.loadAndReconcile(); err != nil {
		return nil, err
	}
	return s, nil
}

// SetClock overrides the wall-clock source (intended for deterministic tests).
func (s *Store) SetClock(fn func() time.Time) {
	s.mu.Lock()
	defer s.mu.Unlock()
	if fn == nil {
		s.now = time.Now
		return
	}
	s.now = fn
}

// Now returns the store's current UTC timestamp.
func (s *Store) Now() time.Time {
	s.mu.RLock()
	fn := s.now
	s.mu.RUnlock()
	return fn().UTC()
}

// Usage returns the currently tracked storage usage and configured hard limit in bytes.
func (s *Store) Usage() (usedBytes int64, maxBytes int64) {
	s.mu.RLock()
	defer s.mu.RUnlock()
	return s.usedBytes, s.maxStorageBytes
}

// DataDir returns the resolved data directory path.
func (s *Store) DataDir() string {
	return s.dataDir
}

// StartSweeper launches the background physical TTL sweeper goroutine until ctx is canceled.
func (s *Store) StartSweeper(ctx context.Context, interval time.Duration, onSweep func(removed int)) {
	if interval <= 0 {
		interval = 5 * time.Minute
	}
	s.wg.Add(1)
	go func() {
		defer s.wg.Done()
		ticker := time.NewTicker(interval)
		defer ticker.Stop()
		for {
			select {
			case <-ctx.Done():
				return
			case <-ticker.C:
				removed := s.SweepExpired()
				if removed > 0 && onSweep != nil {
					onSweep(removed)
				}
			}
		}
	}()
}

// Wait waits for background goroutines (such as the TTL sweeper) to exit cleanly.
func (s *Store) Wait() {
	s.wg.Wait()
}

// PushV1 stores a V1 inbox item and optional image asset while enforcing the disk quota.
func (s *Store) PushV1(item InboxItem, assetKey string, assetData []byte, assetMIME string) (InboxItem, error) {
	if !IsSafeKey(item.ID) {
		return InboxItem{}, ErrInvalidKey
	}
	if assetKey != "" && !IsSafeKey(assetKey) {
		return InboxItem{}, ErrInvalidKey
	}

	s.mu.Lock()
	defer s.mu.Unlock()

	var assetPath string
	var oldAssetSize int64
	if assetKey != "" && len(assetData) > 0 {
		p, err := safeJoin(s.assetsDir, assetKey)
		if err != nil {
			return InboxItem{}, err
		}
		assetPath = p
		if existing, ok := s.assets[assetKey]; ok {
			oldAssetSize = existing.Size
		}
	}

	var oldTextSize int64
	if existing, ok := s.inbox[item.ID]; ok {
		oldTextSize = int64(len(existing.PayloadText))
	}

	incomingDelta := (int64(len(item.PayloadText)) - oldTextSize) + (int64(len(assetData)) - oldAssetSize)
	if s.usedBytes+incomingDelta > s.maxStorageBytes {
		return InboxItem{}, ErrStorageFull
	}

	if assetPath != "" {
		if err := writeFileAtomic(assetPath, assetData); err != nil {
			return InboxItem{}, fmt.Errorf("store: write v1 asset: %w", err)
		}
		s.assets[assetKey] = &AssetMeta{
			Key:  assetKey,
			MIME: assetMIME,
			Size: int64(len(assetData)),
		}
		keyCopy := assetKey
		item.ImageR2Key = &keyCopy
	}

	if item.ExpiresAt.IsZero() {
		item.ExpiresAt = s.now().UTC().Add(s.maxTTL)
	}
	if item.Status == "" {
		item.Status = "pending"
	}

	itemCopy := cloneInboxItem(&item)
	s.inbox[item.ID] = itemCopy
	s.recalcUsedBytesLocked()

	if err := s.saveIndexLocked(); err != nil {
		return InboxItem{}, fmt.Errorf("store: save index: %w", err)
	}
	return *cloneInboxItem(itemCopy), nil
}

// PullV1 returns pending V1 inbox items ordered by created_at ASC up to limit.
func (s *Store) PullV1(limit int) []InboxPullItem {
	if limit <= 0 || limit > 100 {
		limit = 100
	}

	if s.hasExpiredLockedCheck() {
		s.SweepExpired()
	}

	s.mu.RLock()
	defer s.mu.RUnlock()

	now := s.now().UTC()
	pending := make([]*InboxItem, 0, len(s.inbox))
	for _, item := range s.inbox {
		if item.Status != "pending" {
			continue
		}
		if !item.ExpiresAt.IsZero() && !now.Before(item.ExpiresAt) {
			continue
		}
		pending = append(pending, item)
	}

	sort.Slice(pending, func(i, j int) bool {
		if pending[i].CreatedAt == pending[j].CreatedAt {
			return pending[i].ID < pending[j].ID
		}
		return pending[i].CreatedAt < pending[j].CreatedAt
	})

	if len(pending) > limit {
		pending = pending[:limit]
	}

	out := make([]InboxPullItem, 0, len(pending))
	for _, row := range pending {
		var imgKey *string
		var imgURL *string
		if row.ImageR2Key != nil && *row.ImageR2Key != "" {
			k := *row.ImageR2Key
			u := "/api/asset/" + url.PathEscape(k)
			imgKey = &k
			imgURL = &u
		}
		out = append(out, InboxPullItem{
			ID:          row.ID,
			Kind:        row.Kind,
			PayloadText: row.PayloadText,
			ImageR2Key:  imgKey,
			SourceApp:   row.SourceApp,
			Status:      row.Status,
			CreatedAt:   row.CreatedAt,
			ImageURL:    imgURL,
		})
	}
	return out
}

// AckV1 physically removes acked V1 inbox items and any unreferenced image assets,
// reclaiming borrowed-host disk space immediately.
func (s *Store) AckV1(ids []string) (int, error) {
	s.mu.Lock()
	defer s.mu.Unlock()

	acked := 0
	for _, id := range ids {
		item, ok := s.inbox[id]
		if !ok {
			continue
		}
		var assetKey string
		if item.ImageR2Key != nil {
			assetKey = *item.ImageR2Key
		}
		delete(s.inbox, id)
		if assetKey != "" && !s.isAssetReferencedLocked(assetKey) {
			s.removeAssetLocked(assetKey)
		}
		acked++
	}

	if acked > 0 {
		s.recalcUsedBytesLocked()
		if err := s.saveIndexLocked(); err != nil {
			return acked, fmt.Errorf("store: save index after v1 ack: %w", err)
		}
	}
	return acked, nil
}

// SyncSnapshot upserts mobile_cards (with optional thumbnails) and mobile_schedules.
func (s *Store) SyncSnapshot(cards []SnapshotCardInput, schedules []MobileSchedule) (int, int, error) {
	s.mu.Lock()
	defer s.mu.Unlock()

	// Pre-calculate net asset storage delta so quota check is strictly atomic.
	projectedAssets := make(map[string]int64, len(cards))
	for _, in := range cards {
		if len(in.ThumbData) == 0 || in.Card.ThumbR2Key == "" {
			continue
		}
		if !IsSafeKey(in.Card.ThumbR2Key) {
			return 0, 0, ErrInvalidKey
		}
		projectedAssets[in.Card.ThumbR2Key] = int64(len(in.ThumbData))
	}

	var netDelta int64
	for key, newSize := range projectedAssets {
		if existing, ok := s.assets[key]; ok {
			netDelta += newSize - existing.Size
		} else {
			netDelta += newSize
		}
	}
	if s.usedBytes+netDelta > s.maxStorageBytes {
		return 0, 0, ErrStorageFull
	}

	syncedCards := 0
	oldThumbKeys := make([]string, 0)
	for _, in := range cards {
		if in.Card.RecordID == "" {
			continue
		}
		if len(in.ThumbData) > 0 && in.Card.ThumbR2Key != "" {
			p, err := safeJoin(s.assetsDir, in.Card.ThumbR2Key)
			if err != nil {
				return 0, 0, err
			}
			if err := writeFileAtomic(p, in.ThumbData); err != nil {
				return 0, 0, fmt.Errorf("store: write snapshot thumb: %w", err)
			}
			s.assets[in.Card.ThumbR2Key] = &AssetMeta{
				Key:  in.Card.ThumbR2Key,
				MIME: in.ThumbMIME,
				Size: int64(len(in.ThumbData)),
			}
		}
		if prev, ok := s.cards[in.Card.RecordID]; ok && prev.ThumbR2Key != "" && prev.ThumbR2Key != in.Card.ThumbR2Key {
			oldThumbKeys = append(oldThumbKeys, prev.ThumbR2Key)
		}
		c := in.Card
		c.ThumbURL = nil
		s.cards[c.RecordID] = &c
		syncedCards++
	}

	for _, oldKey := range oldThumbKeys {
		if !s.isAssetReferencedLocked(oldKey) {
			s.removeAssetLocked(oldKey)
		}
	}

	syncedSchedules := 0
	for _, item := range schedules {
		if item.Title == "" {
			continue
		}
		copyItem := item
		s.schedules[copyItem.ID] = &copyItem
		syncedSchedules++
	}

	s.recalcUsedBytesLocked()
	if err := s.saveIndexLocked(); err != nil {
		return syncedCards, syncedSchedules, fmt.Errorf("store: save index after snapshot: %w", err)
	}
	return syncedCards, syncedSchedules, nil
}

// ListFeed returns up to limit mobile cards ordered by updated_at DESC.
func (s *Store) ListFeed(limit int) []MobileCard {
	if limit <= 0 {
		limit = 30
	}

	s.mu.RLock()
	defer s.mu.RUnlock()

	list := make([]MobileCard, 0, len(s.cards))
	for _, c := range s.cards {
		copyCard := *c
		if copyCard.ThumbR2Key != "" {
			u := "/api/asset/" + url.PathEscape(copyCard.ThumbR2Key)
			copyCard.ThumbURL = &u
		} else {
			copyCard.ThumbURL = nil
		}
		list = append(list, copyCard)
	}

	sort.Slice(list, func(i, j int) bool {
		if list[i].UpdatedAt == list[j].UpdatedAt {
			return list[i].RecordID < list[j].RecordID
		}
		return list[i].UpdatedAt > list[j].UpdatedAt
	})

	if len(list) > limit {
		list = list[:limit]
	}
	return list
}

// ListSchedule returns all mobile schedules ordered by start_at ASC.
func (s *Store) ListSchedule() []MobileSchedule {
	s.mu.RLock()
	defer s.mu.RUnlock()

	list := make([]MobileSchedule, 0, len(s.schedules))
	for _, item := range s.schedules {
		list = append(list, *item)
	}

	sort.Slice(list, func(i, j int) bool {
		if list[i].StartAt == list[j].StartAt {
			return list[i].ID < list[j].ID
		}
		return list[i].StartAt < list[j].StartAt
	})
	return list
}

// GetAsset reads a V1 asset and its MIME type safely from assets/.
func (s *Store) GetAsset(key string) ([]byte, string, error) {
	if !IsSafeKey(key) {
		return nil, "", ErrInvalidKey
	}

	s.mu.RLock()
	meta, ok := s.assets[key]
	if !ok {
		s.mu.RUnlock()
		return nil, "", ErrNotFound
	}
	mimeType := meta.MIME
	s.mu.RUnlock()

	p, err := safeJoin(s.assetsDir, key)
	if err != nil {
		return nil, "", ErrInvalidKey
	}
	data, err := os.ReadFile(p)
	if err != nil {
		if errors.Is(err, os.ErrNotExist) {
			return nil, "", ErrNotFound
		}
		return nil, "", fmt.Errorf("store: read asset: %w", err)
	}
	if mimeType == "" {
		mimeType = inferMIMEFromKey(key)
	}
	return data, mimeType, nil
}

// PushE2EE persists an encrypted envelope and optional encrypted binary blob on disk,
// strictly enforcing the global storage quota.
func (s *Store) PushE2EE(env E2EEEnvelope, deviceID string, createdAt, expiresAt time.Time, blob []byte) (E2EEMeta, error) {
	if !IsSafeKey(env.CaptureID) {
		return E2EEMeta{}, ErrInvalidKey
	}

	envBytes, err := json.Marshal(env)
	if err != nil {
		return E2EEMeta{}, fmt.Errorf("store: marshal e2ee envelope: %w", err)
	}

	envPath, err := safeJoin(s.e2eeDir, env.CaptureID+".json")
	if err != nil {
		return E2EEMeta{}, err
	}
	blobPath, err := safeJoin(s.e2eeDir, env.CaptureID+".blob")
	if err != nil {
		return E2EEMeta{}, err
	}

	s.mu.Lock()
	defer s.mu.Unlock()

	var oldSize int64
	if prev, ok := s.e2ee[env.CaptureID]; ok {
		oldSize = prev.EnvelopeLen + prev.BlobLen
	}
	newSize := int64(len(envBytes)) + int64(len(blob))
	if s.usedBytes-oldSize+newSize > s.maxStorageBytes {
		return E2EEMeta{}, ErrStorageFull
	}

	if err := writeFileAtomic(envPath, envBytes); err != nil {
		return E2EEMeta{}, fmt.Errorf("store: write e2ee envelope: %w", err)
	}
	if len(blob) > 0 {
		if err := writeFileAtomic(blobPath, blob); err != nil {
			_ = os.Remove(envPath)
			return E2EEMeta{}, fmt.Errorf("store: write e2ee blob: %w", err)
		}
	} else {
		_ = os.Remove(blobPath)
	}

	delete(s.expiredE2EE, env.CaptureID)
	meta := &E2EEMeta{
		ID:          env.CaptureID,
		DeviceID:    deviceID,
		CreatedAt:   createdAt.UTC(),
		ExpiresAt:   expiresAt.UTC(),
		EnvelopeLen: int64(len(envBytes)),
		HasBlob:     len(blob) > 0,
		BlobLen:     int64(len(blob)),
	}
	s.e2ee[env.CaptureID] = meta
	s.recalcUsedBytesLocked()

	if err := s.saveIndexLocked(); err != nil {
		return E2EEMeta{}, fmt.Errorf("store: save index after e2ee push: %w", err)
	}
	return *meta, nil
}

// PullE2EE returns only non-expired E2EE envelopes and routing metadata ordered by created_at ASC.
func (s *Store) PullE2EE(limit int) ([]E2EEPullItem, error) {
	if limit <= 0 || limit > 100 {
		limit = 100
	}

	if s.hasExpiredLockedCheck() {
		s.SweepExpired()
	}

	s.mu.RLock()
	defer s.mu.RUnlock()

	now := s.now().UTC()
	metas := make([]*E2EEMeta, 0, len(s.e2ee))
	for _, m := range s.e2ee {
		if !now.Before(m.ExpiresAt) {
			continue
		}
		metas = append(metas, m)
	}

	sort.Slice(metas, func(i, j int) bool {
		if metas[i].CreatedAt.Equal(metas[j].CreatedAt) {
			return metas[i].ID < metas[j].ID
		}
		return metas[i].CreatedAt.Before(metas[j].CreatedAt)
	})

	if len(metas) > limit {
		metas = metas[:limit]
	}

	items := make([]E2EEPullItem, 0, len(metas))
	for _, m := range metas {
		envPath, err := safeJoin(s.e2eeDir, m.ID+".json")
		if err != nil {
			continue
		}
		raw, err := os.ReadFile(envPath)
		if err != nil {
			continue
		}
		var env E2EEEnvelope
		if err := json.Unmarshal(raw, &env); err != nil {
			continue
		}
		var blobURL *string
		if m.HasBlob {
			u := "/api/v1/e2ee/blob/" + url.PathEscape(m.ID)
			blobURL = &u
		}
		items = append(items, E2EEPullItem{
			ID:            m.ID,
			SchemaVersion: env.SchemaVersion,
			CaptureID:     env.CaptureID,
			DeviceID:      m.DeviceID,
			CreatedAt:     env.CreatedAt,
			ExpiresAt:     env.ExpiresAt,
			Enc:           env.Enc,
			KDF:           env.KDF,
			KeyID:         env.KeyID,
			Nonce:         env.Nonce,
			AAD:           env.AAD,
			Ciphertext:    env.Ciphertext,
			HasBlob:       m.HasBlob,
			BlobSize:      m.BlobLen,
			BlobURL:       blobURL,
		})
	}
	return items, nil
}

// GetE2EEBlob returns the encrypted binary blob for an E2EE record.
// If the record has expired, it physically purges the files from disk and returns ErrExpired.
func (s *Store) GetE2EEBlob(id string) ([]byte, error) {
	if !IsSafeKey(id) {
		return nil, ErrInvalidKey
	}

	s.mu.RLock()
	now := s.now().UTC()
	meta, ok := s.e2ee[id]
	if ok && !now.Before(meta.ExpiresAt) {
		s.mu.RUnlock()
		s.expireSingleE2EE(id)
		return nil, ErrExpired
	}
	if !ok {
		_, wasExpired := s.expiredE2EE[id]
		s.mu.RUnlock()
		if wasExpired {
			return nil, ErrExpired
		}
		return nil, ErrNotFound
	}
	if !meta.HasBlob {
		s.mu.RUnlock()
		return nil, ErrNotFound
	}
	blobPath, err := safeJoin(s.e2eeDir, id+".blob")
	if err != nil {
		s.mu.RUnlock()
		return nil, ErrInvalidKey
	}
	data, err := os.ReadFile(blobPath)
	s.mu.RUnlock()
	if err != nil {
		if errors.Is(err, os.ErrNotExist) {
			return nil, ErrNotFound
		}
		return nil, fmt.Errorf("store: read e2ee blob: %w", err)
	}
	return data, nil
}

// AckE2EE immediately deletes the ciphertext envelope and encrypted blob files from disk
// via os.Remove and atomically updates the storage quota accounting.
func (s *Store) AckE2EE(ids []string) (int, int64, error) {
	s.mu.Lock()
	defer s.mu.Unlock()

	acked := 0
	for _, id := range ids {
		if !IsSafeKey(id) {
			continue
		}
		if _, ok := s.e2ee[id]; !ok {
			continue
		}
		s.removeE2EEFilesLocked(id)
		delete(s.e2ee, id)
		delete(s.expiredE2EE, id)
		acked++
	}

	if acked > 0 {
		s.recalcUsedBytesLocked()
		if err := s.saveIndexLocked(); err != nil {
			return acked, s.usedBytes, fmt.Errorf("store: save index after e2ee ack: %w", err)
		}
	}
	return acked, s.usedBytes, nil
}

// SweepExpired physically deletes all expired E2EE records and expired V1 inbox records
// from disk, updates quota usage, and persists the cleaned index.
func (s *Store) SweepExpired() int {
	s.mu.Lock()
	defer s.mu.Unlock()

	removed := s.sweepLocked(s.now().UTC())
	if removed > 0 {
		s.recalcUsedBytesLocked()
		_ = s.saveIndexLocked()
	}
	return removed
}

func (s *Store) expireSingleE2EE(id string) {
	s.mu.Lock()
	defer s.mu.Unlock()

	meta, ok := s.e2ee[id]
	if !ok {
		return
	}
	now := s.now().UTC()
	if now.Before(meta.ExpiresAt) {
		return
	}
	s.removeE2EEFilesLocked(id)
	delete(s.e2ee, id)
	s.recordExpiredTombstoneLocked(id, meta.ExpiresAt, now)
	s.recalcUsedBytesLocked()
	_ = s.saveIndexLocked()
}

func (s *Store) hasExpiredLockedCheck() bool {
	s.mu.RLock()
	defer s.mu.RUnlock()
	now := s.now().UTC()
	for _, m := range s.e2ee {
		if !now.Before(m.ExpiresAt) {
			return true
		}
	}
	for _, item := range s.inbox {
		if !item.ExpiresAt.IsZero() && !now.Before(item.ExpiresAt) {
			return true
		}
	}
	return false
}

func (s *Store) sweepLocked(now time.Time) int {
	removed := 0
	for id, meta := range s.e2ee {
		if !now.Before(meta.ExpiresAt) {
			s.removeE2EEFilesLocked(id)
			delete(s.e2ee, id)
			s.recordExpiredTombstoneLocked(id, meta.ExpiresAt, now)
			removed++
		}
	}

	for id, item := range s.inbox {
		if !item.ExpiresAt.IsZero() && !now.Before(item.ExpiresAt) {
			var assetKey string
			if item.ImageR2Key != nil {
				assetKey = *item.ImageR2Key
			}
			delete(s.inbox, id)
			if assetKey != "" && !s.isAssetReferencedLocked(assetKey) {
				s.removeAssetLocked(assetKey)
			}
			removed++
		}
	}

	s.pruneTombstonesLocked(now)
	return removed
}

func (s *Store) recordExpiredTombstoneLocked(id string, expiresAt, now time.Time) {
	s.expiredE2EE[id] = expiresAt
	if len(s.expiredE2EE) > maxExpiredTombstones {
		s.pruneTombstonesLocked(now)
	}
}

func (s *Store) pruneTombstonesLocked(now time.Time) {
	for id, exp := range s.expiredE2EE {
		if now.Sub(exp) > expiredTombstoneTTL {
			delete(s.expiredE2EE, id)
		}
	}
	for len(s.expiredE2EE) > maxExpiredTombstones {
		var oldestID string
		var oldestTime time.Time
		first := true
		for id, exp := range s.expiredE2EE {
			if first || exp.Before(oldestTime) {
				oldestID = id
				oldestTime = exp
				first = false
			}
		}
		if oldestID == "" {
			break
		}
		delete(s.expiredE2EE, oldestID)
	}
}

func (s *Store) removeE2EEFilesLocked(id string) {
	if envPath, err := safeJoin(s.e2eeDir, id+".json"); err == nil {
		_ = os.Remove(envPath)
	}
	if blobPath, err := safeJoin(s.e2eeDir, id+".blob"); err == nil {
		_ = os.Remove(blobPath)
	}
}

func (s *Store) removeAssetLocked(key string) {
	if p, err := safeJoin(s.assetsDir, key); err == nil {
		_ = os.Remove(p)
	}
	delete(s.assets, key)
}

func (s *Store) isAssetReferencedLocked(key string) bool {
	for _, item := range s.inbox {
		if item.ImageR2Key != nil && *item.ImageR2Key == key {
			return true
		}
	}
	for _, c := range s.cards {
		if c.ThumbR2Key == key {
			return true
		}
	}
	return false
}

func (s *Store) recalcUsedBytesLocked() {
	var total int64
	for _, a := range s.assets {
		total += a.Size
	}
	for _, item := range s.inbox {
		total += int64(len(item.PayloadText))
	}
	for _, m := range s.e2ee {
		total += m.EnvelopeLen + m.BlobLen
	}
	if total < 0 {
		total = 0
	}
	s.usedBytes = total
}

func (s *Store) saveIndexLocked() error {
	idx := diskIndex{
		Version:     indexVersion,
		Inbox:       s.inbox,
		Cards:       s.cards,
		Schedules:   s.schedules,
		Assets:      s.assets,
		E2EE:        s.e2ee,
		ExpiredE2EE: s.expiredE2EE,
	}
	raw, err := json.Marshal(idx)
	if err != nil {
		return err
	}
	return writeFileAtomic(s.indexPath, raw)
}

func (s *Store) loadAndReconcile() error {
	for _, dir := range []string{s.metaDir, s.assetsDir, s.e2eeDir} {
		cleanTempFiles(dir)
	}

	raw, err := os.ReadFile(s.indexPath)
	if err != nil && !errors.Is(err, os.ErrNotExist) {
		return fmt.Errorf("store: read index: %w", err)
	}
	if err == nil && len(raw) > 0 {
		var idx diskIndex
		if err := json.Unmarshal(raw, &idx); err != nil {
			return fmt.Errorf("store: parse index: %w", err)
		}
		if idx.Inbox != nil {
			s.inbox = idx.Inbox
		}
		if idx.Cards != nil {
			s.cards = idx.Cards
		}
		if idx.Schedules != nil {
			s.schedules = idx.Schedules
		}
		if idx.Assets != nil {
			s.assets = idx.Assets
		}
		if idx.E2EE != nil {
			s.e2ee = idx.E2EE
		}
		if idx.ExpiredE2EE != nil {
			s.expiredE2EE = idx.ExpiredE2EE
		}
	}

	// Reconcile assets with disk reality.
	for key, meta := range s.assets {
		p, err := safeJoin(s.assetsDir, key)
		if err != nil {
			delete(s.assets, key)
			continue
		}
		info, err := os.Stat(p)
		if err != nil || info.IsDir() {
			delete(s.assets, key)
			continue
		}
		meta.Size = info.Size()
	}
	if entries, err := os.ReadDir(s.assetsDir); err == nil {
		for _, entry := range entries {
			if entry.IsDir() {
				continue
			}
			name := entry.Name()
			if _, ok := s.assets[name]; !ok {
				_ = os.Remove(filepath.Join(s.assetsDir, name))
			}
		}
	}

	// Reconcile E2EE envelopes/blobs with disk reality.
	for id, meta := range s.e2ee {
		envPath, err := safeJoin(s.e2eeDir, id+".json")
		if err != nil {
			delete(s.e2ee, id)
			continue
		}
		envInfo, err := os.Stat(envPath)
		if err != nil || envInfo.IsDir() {
			s.removeE2EEFilesLocked(id)
			delete(s.e2ee, id)
			continue
		}
		meta.EnvelopeLen = envInfo.Size()
		if meta.HasBlob {
			blobPath, err := safeJoin(s.e2eeDir, id+".blob")
			if err != nil {
				meta.HasBlob = false
				meta.BlobLen = 0
				continue
			}
			blobInfo, err := os.Stat(blobPath)
			if err != nil || blobInfo.IsDir() {
				meta.HasBlob = false
				meta.BlobLen = 0
			} else {
				meta.BlobLen = blobInfo.Size()
			}
		} else {
			meta.BlobLen = 0
		}
	}
	if entries, err := os.ReadDir(s.e2eeDir); err == nil {
		for _, entry := range entries {
			if entry.IsDir() {
				continue
			}
			name := entry.Name()
			var id string
			switch {
			case strings.HasSuffix(name, ".json"):
				id = strings.TrimSuffix(name, ".json")
			case strings.HasSuffix(name, ".blob"):
				id = strings.TrimSuffix(name, ".blob")
			default:
				_ = os.Remove(filepath.Join(s.e2eeDir, name))
				continue
			}
			if _, ok := s.e2ee[id]; !ok {
				_ = os.Remove(filepath.Join(s.e2eeDir, name))
			}
		}
	}

	s.sweepLocked(s.now().UTC())
	s.recalcUsedBytesLocked()
	return s.saveIndexLocked()
}

func cleanTempFiles(dir string) {
	entries, err := os.ReadDir(dir)
	if err != nil {
		return
	}
	for _, entry := range entries {
		if !entry.IsDir() && strings.HasPrefix(entry.Name(), ".tmp-") {
			_ = os.Remove(filepath.Join(dir, entry.Name()))
		}
	}
}

func safeJoin(baseDir, name string) (string, error) {
	if name == "" || strings.Contains(name, "..") || strings.ContainsAny(name, `/\`) {
		return "", ErrInvalidKey
	}
	target := filepath.Join(baseDir, name)
	rel, err := filepath.Rel(baseDir, target)
	if err != nil || rel != name || strings.HasPrefix(rel, "..") {
		return "", ErrInvalidKey
	}
	return target, nil
}

func writeFileAtomic(path string, data []byte) error {
	dir := filepath.Dir(path)
	tmp, err := os.CreateTemp(dir, ".tmp-*")
	if err != nil {
		return err
	}
	tmpPath := tmp.Name()
	cleanup := true
	defer func() {
		if cleanup {
			_ = os.Remove(tmpPath)
		}
	}()

	if err := tmp.Chmod(filePerm); err != nil {
		// On Windows chmod is limited; ignore non-fatal errors only if chmod isn't supported,
		// otherwise fail cleanly on POSIX. Still safe to check best-effort? Wait: os.File.Chmod
		// returns nil on Windows for 0600, so checking error works on both Linux and Windows!
		_ = tmp.Close()
		return err
	}
	if _, err := tmp.Write(data); err != nil {
		_ = tmp.Close()
		return err
	}
	if err := tmp.Sync(); err != nil {
		_ = tmp.Close()
		return err
	}
	if err := tmp.Close(); err != nil {
		return err
	}
	if err := os.Rename(tmpPath, path); err != nil {
		return err
	}
	cleanup = false
	return nil
}

func cloneInboxItem(src *InboxItem) *InboxItem {
	cp := *src
	if src.ImageR2Key != nil {
		k := *src.ImageR2Key
		cp.ImageR2Key = &k
	}
	return &cp
}

func inferMIMEFromKey(key string) string {
	lower := strings.ToLower(key)
	switch {
	case strings.HasSuffix(lower, ".png"):
		return "image/png"
	case strings.HasSuffix(lower, ".jpg"), strings.HasSuffix(lower, ".jpeg"):
		return "image/jpeg"
	case strings.HasSuffix(lower, ".webp"):
		return "image/webp"
	case strings.HasSuffix(lower, ".gif"):
		return "image/gif"
	default:
		return "application/octet-stream"
	}
}
