package config

import (
	"errors"
	"fmt"
	"os"
	"strconv"
	"strings"
	"time"
)

const (
	// MaxV1ImageBytes matches cloudflare/worker.js (8 MiB raw image bytes).
	MaxV1ImageBytes = 8 * 1024 * 1024
	// MaxE2EEPayloadBytes caps total E2EE envelope + encrypted binary blob size (12 MiB).
	MaxE2EEPayloadBytes = 12 * 1024 * 1024
	// MaxV1JSONBodyBytes accommodates 8 MiB base64-encoded image (~10.7 MiB) plus JSON metadata.
	MaxV1JSONBodyBytes = 16 * 1024 * 1024
)

// Config holds runtime settings loaded strictly from environment variables.
type Config struct {
	ListenAddr        string
	APIToken          string
	DataDir           string
	RequireE2EE       bool
	MaxStorageMB      int64
	MaxStorageBytes   int64
	MaxTTL            time.Duration
	DefaultTTL        time.Duration
	SweepInterval     time.Duration
	AllowedOrigin     string
	RateLimitRPS      float64
	RateLimitBurst    int
	TrustProxy        bool
	ReadHeaderTimeout time.Duration
	ReadTimeout       time.Duration
	WriteTimeout      time.Duration
	IdleTimeout       time.Duration
	ShutdownTimeout   time.Duration
}

// LoadFromEnv reads and validates configuration from process environment variables.
// It fails fast if ZHISHU_API_TOKEN is missing or blank.
func LoadFromEnv() (Config, error) {
	return Load(os.Getenv)
}

// Load reads and validates configuration using the supplied lookup function.
func Load(getenv func(string) string) (Config, error) {
	cfg := Config{
		ListenAddr:        ":8787",
		DataDir:           "./data",
		RequireE2EE:       false,
		MaxStorageMB:      512,
		MaxTTL:            168 * time.Hour,
		DefaultTTL:        24 * time.Hour,
		SweepInterval:     5 * time.Minute,
		AllowedOrigin:     "",
		RateLimitRPS:      20.0,
		RateLimitBurst:    40,
		TrustProxy:        false,
		ReadHeaderTimeout: 10 * time.Second,
		ReadTimeout:       30 * time.Second,
		WriteTimeout:      30 * time.Second,
		IdleTimeout:       60 * time.Second,
		ShutdownTimeout:   10 * time.Second,
	}

	token := strings.TrimSpace(getenv("ZHISHU_API_TOKEN"))
	if token == "" {
		return Config{}, errors.New("ZHISHU_API_TOKEN is required and must not be empty (refusing to start without a strong Bearer token)")
	}
	cfg.APIToken = token

	if v := strings.TrimSpace(getenv("ZHISHU_LISTEN_ADDR")); v != "" {
		cfg.ListenAddr = v
	}
	if v := strings.TrimSpace(getenv("ZHISHU_DATA_DIR")); v != "" {
		cfg.DataDir = v
	}
	if v := strings.TrimSpace(getenv("ZHISHU_ALLOWED_ORIGIN")); v != "" {
		cfg.AllowedOrigin = v
	}

	if v := strings.TrimSpace(getenv("ZHISHU_REQUIRE_E2EE")); v != "" {
		b, err := strconv.ParseBool(v)
		if err != nil {
			return Config{}, fmt.Errorf("invalid ZHISHU_REQUIRE_E2EE %q: %w", v, err)
		}
		cfg.RequireE2EE = b
	}

	if v := strings.TrimSpace(getenv("ZHISHU_TRUST_PROXY")); v != "" {
		b, err := strconv.ParseBool(v)
		if err != nil {
			return Config{}, fmt.Errorf("invalid ZHISHU_TRUST_PROXY %q: %w", v, err)
		}
		cfg.TrustProxy = b
	}

	if v := strings.TrimSpace(getenv("ZHISHU_MAX_STORAGE_MB")); v != "" {
		mb, err := strconv.ParseInt(v, 10, 64)
		if err != nil || mb <= 0 {
			return Config{}, fmt.Errorf("invalid ZHISHU_MAX_STORAGE_MB %q: must be a positive integer", v)
		}
		cfg.MaxStorageMB = mb
	}
	cfg.MaxStorageBytes = cfg.MaxStorageMB * 1024 * 1024

	if v := strings.TrimSpace(getenv("ZHISHU_MAX_TTL_HOURS")); v != "" {
		hours, err := strconv.Atoi(v)
		if err != nil || hours <= 0 {
			return Config{}, fmt.Errorf("invalid ZHISHU_MAX_TTL_HOURS %q: must be a positive integer", v)
		}
		cfg.MaxTTL = time.Duration(hours) * time.Hour
	}

	if v := strings.TrimSpace(getenv("ZHISHU_DEFAULT_TTL_HOURS")); v != "" {
		hours, err := strconv.Atoi(v)
		if err != nil || hours <= 0 {
			return Config{}, fmt.Errorf("invalid ZHISHU_DEFAULT_TTL_HOURS %q: must be a positive integer", v)
		}
		cfg.DefaultTTL = time.Duration(hours) * time.Hour
	}
	if cfg.DefaultTTL > cfg.MaxTTL {
		cfg.DefaultTTL = cfg.MaxTTL
	}

	if v := strings.TrimSpace(getenv("ZHISHU_SWEEP_INTERVAL")); v != "" {
		d, err := time.ParseDuration(v)
		if err != nil || d <= 0 {
			return Config{}, fmt.Errorf("invalid ZHISHU_SWEEP_INTERVAL %q: must be a positive duration (e.g. 5m, 30s)", v)
		}
		cfg.SweepInterval = d
	}

	if v := strings.TrimSpace(getenv("ZHISHU_RATE_LIMIT_RPS")); v != "" {
		rps, err := strconv.ParseFloat(v, 64)
		if err != nil || rps <= 0 {
			return Config{}, fmt.Errorf("invalid ZHISHU_RATE_LIMIT_RPS %q: must be > 0", v)
		}
		cfg.RateLimitRPS = rps
	}

	if v := strings.TrimSpace(getenv("ZHISHU_RATE_LIMIT_BURST")); v != "" {
		burst, err := strconv.Atoi(v)
		if err != nil || burst <= 0 {
			return Config{}, fmt.Errorf("invalid ZHISHU_RATE_LIMIT_BURST %q: must be a positive integer", v)
		}
		cfg.RateLimitBurst = burst
	}

	return cfg, nil
}

// SafeSummary returns a log-safe summary without leaking secrets.
func (c Config) SafeSummary() string {
	return fmt.Sprintf(
		"listen=%s data_dir=%s require_e2ee=%t max_storage_mb=%d max_ttl=%s sweep_interval=%s rate_limit_rps=%.1f burst=%d",
		c.ListenAddr,
		c.DataDir,
		c.RequireE2EE,
		c.MaxStorageMB,
		c.MaxTTL,
		c.SweepInterval,
		c.RateLimitRPS,
		c.RateLimitBurst,
	)
}
