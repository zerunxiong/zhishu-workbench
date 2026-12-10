package auth

import (
	"crypto/sha256"
	"crypto/subtle"
	"encoding/json"
	"errors"
	"math"
	"net"
	"net/http"
	"strconv"
	"strings"
	"sync"
	"time"
)

const (
	maxRateLimitBuckets = 10000
	bucketStaleTTL      = 10 * time.Minute
	maxDeviceIDLen      = 128
)

// ErrorPayload is the unified JSON error shape matching cloudflare/worker.js.
type ErrorPayload struct {
	Error string `json:"error"`
}

// WriteJSON writes a no-store UTF-8 JSON response.
func WriteJSON(w http.ResponseWriter, status int, payload any) {
	body, err := json.Marshal(payload)
	if err != nil {
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		w.Header().Set("Cache-Control", "no-store")
		w.WriteHeader(http.StatusInternalServerError)
		_, _ = w.Write([]byte(`{"error":"internal_error"}`))
		return
	}
	w.Header().Set("Content-Type", "application/json; charset=utf-8")
	w.Header().Set("Cache-Control", "no-store")
	w.WriteHeader(status)
	_, _ = w.Write(body)
}

// WriteError writes a unified JSON error response: {"error":"<code>"}.
func WriteError(w http.ResponseWriter, status int, code string) {
	WriteJSON(w, status, ErrorPayload{Error: code})
}

// Authenticator validates Bearer tokens using SHA-256 length normalization
// followed by crypto/subtle.ConstantTimeCompare to prevent timing side-channels.
type Authenticator struct {
	tokenHash [32]byte
}

// NewAuthenticator creates an Authenticator for a non-empty API token.
func NewAuthenticator(apiToken string) (*Authenticator, error) {
	trimmed := strings.TrimSpace(apiToken)
	if trimmed == "" {
		return nil, errors.New("api token must not be empty")
	}
	return &Authenticator{
		tokenHash: sha256.Sum256([]byte(trimmed)),
	}, nil
}

// VerifyToken validates a raw token string in constant time.
func (a *Authenticator) VerifyToken(presented string) bool {
	trimmed := strings.TrimSpace(presented)
	if trimmed == "" {
		return false
	}
	presentedHash := sha256.Sum256([]byte(trimmed))
	return subtle.ConstantTimeCompare(presentedHash[:], a.tokenHash[:]) == 1
}

// VerifyRequest extracts and verifies the Authorization: Bearer <token> header.
func (a *Authenticator) VerifyRequest(r *http.Request) bool {
	header := r.Header.Get("Authorization")
	const prefix = "Bearer "
	if !strings.HasPrefix(header, prefix) {
		return false
	}
	return a.VerifyToken(header[len(prefix):])
}

type tokenBucket struct {
	tokens   float64
	lastTime time.Time
	lastSeen time.Time
}

// RateLimiter implements a bounded-memory token bucket limiter keyed by
// authenticated X-Device-Id or client IP.
type RateLimiter struct {
	mu         sync.Mutex
	rps        float64
	burst      float64
	trustProxy bool
	now        func() time.Time
	buckets    map[string]*tokenBucket
}

// NewRateLimiter constructs a token bucket RateLimiter.
func NewRateLimiter(rps float64, burst int, trustProxy bool) *RateLimiter {
	if rps <= 0 {
		rps = 20.0
	}
	if burst <= 0 {
		burst = 40
	}
	return &RateLimiter{
		rps:        rps,
		burst:      float64(burst),
		trustProxy: trustProxy,
		now:        time.Now,
		buckets:    make(map[string]*tokenBucket),
	}
}

// SetClock overrides the clock used by the rate limiter (intended for tests).
func (rl *RateLimiter) SetClock(fn func() time.Time) {
	rl.mu.Lock()
	defer rl.mu.Unlock()
	if fn == nil {
		rl.now = time.Now
		return
	}
	rl.now = fn
}

// Allow checks whether a request for the given key may proceed and returns
// a suggested Retry-After duration in whole seconds (>= 1) when rejected.
func (rl *RateLimiter) Allow(key string) (bool, int) {
	rl.mu.Lock()
	defer rl.mu.Unlock()

	now := rl.now()
	b, ok := rl.buckets[key]
	if !ok {
		if len(rl.buckets) >= maxRateLimitBuckets {
			rl.evictLocked(now)
		}
		b = &tokenBucket{
			tokens:   rl.burst,
			lastTime: now,
			lastSeen: now,
		}
		rl.buckets[key] = b
	}

	elapsed := now.Sub(b.lastTime).Seconds()
	if elapsed > 0 {
		b.tokens += elapsed * rl.rps
		if b.tokens > rl.burst {
			b.tokens = rl.burst
		}
		b.lastTime = now
	}
	b.lastSeen = now

	if b.tokens >= 1.0 {
		b.tokens -= 1.0
		return true, 0
	}

	needed := 1.0 - b.tokens
	waitSec := int(math.Ceil(needed / rl.rps))
	if waitSec < 1 {
		waitSec = 1
	}
	return false, waitSec
}

func (rl *RateLimiter) evictLocked(now time.Time) {
	for k, b := range rl.buckets {
		if now.Sub(b.lastSeen) > bucketStaleTTL {
			delete(rl.buckets, k)
		}
	}
	// If still at capacity under a flood, trim oldest entries down to 75% capacity.
	target := (maxRateLimitBuckets * 3) / 4
	for len(rl.buckets) > target {
		var oldestKey string
		var oldestTime time.Time
		first := true
		for k, b := range rl.buckets {
			if first || b.lastSeen.Before(oldestTime) {
				oldestKey = k
				oldestTime = b.lastSeen
				first = false
			}
		}
		if oldestKey == "" {
			break
		}
		delete(rl.buckets, oldestKey)
	}
}

// Protect enforces constant-time Bearer authentication and token-bucket rate limiting.
// Unauthenticated requests are rate-limited by client IP so attackers cannot bypass
// throttling by rotating X-Device-Id; authenticated requests are keyed by X-Device-Id
// when present (avoiding NAT cross-talk) or by client IP otherwise.
func Protect(authenticator *Authenticator, limiter *RateLimiter, next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		authed := authenticator.VerifyRequest(r)
		if !authed {
			if limiter != nil {
				ipKey := "ip:" + ClientIP(r, limiter.trustProxy)
				if ok, retryAfter := limiter.Allow(ipKey); !ok {
					w.Header().Set("Retry-After", strconv.Itoa(retryAfter))
					WriteError(w, http.StatusTooManyRequests, "rate_limited")
					return
				}
			}
			WriteError(w, http.StatusUnauthorized, "unauthorized")
			return
		}

		if limiter != nil {
			key := "ip:" + ClientIP(r, limiter.trustProxy)
			if devID := SanitizeDeviceID(r.Header.Get("X-Device-Id")); devID != "" {
				key = "dev:" + devID
			}
			if ok, retryAfter := limiter.Allow(key); !ok {
				w.Header().Set("Retry-After", strconv.Itoa(retryAfter))
				WriteError(w, http.StatusTooManyRequests, "rate_limited")
				return
			}
		}

		next.ServeHTTP(w, r)
	})
}

// SanitizeDeviceID trims and validates an X-Device-Id header value.
// Returns "" if empty or containing control/unsafe characters.
func SanitizeDeviceID(raw string) string {
	s := strings.TrimSpace(raw)
	if s == "" || len(s) > maxDeviceIDLen {
		return ""
	}
	for i := 0; i < len(s); i++ {
		c := s[i]
		if c < 0x21 || c > 0x7e {
			return ""
		}
	}
	return s
}

// ClientIP extracts the caller IP address from RemoteAddr (or proxy headers if trusted).
func ClientIP(r *http.Request, trustProxy bool) string {
	if trustProxy {
		if xff := strings.TrimSpace(r.Header.Get("X-Forwarded-For")); xff != "" {
			parts := strings.Split(xff, ",")
			if len(parts) > 0 {
				candidate := strings.TrimSpace(parts[0])
				if net.ParseIP(candidate) != nil {
					return candidate
				}
			}
		}
		if xri := strings.TrimSpace(r.Header.Get("X-Real-IP")); xri != "" {
			if net.ParseIP(xri) != nil {
				return xri
			}
		}
	}
	host, _, err := net.SplitHostPort(strings.TrimSpace(r.RemoteAddr))
	if err == nil && host != "" {
		return host
	}
	if addr := strings.TrimSpace(r.RemoteAddr); addr != "" {
		return addr
	}
	return "unknown"
}
