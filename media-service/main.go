package main

import (
	"crypto/aes"
	"crypto/cipher"
	"crypto/hmac"
	"crypto/rand"
	"encoding/base64"
	"encoding/hex"
	"encoding/json"
	"errors"
	"log"
	"net/http"
	"os"
	"strings"
	"time"
)

type Claims struct {
	Subject  int64  `json:"sub"`
	CourseID int64  `json:"course_id"`
	AssetKey string `json:"asset_key"`
	IssuedAt int64  `json:"iat"`
	Expires  int64  `json:"exp"`
	TokenID  string `json:"jti"`
}

type IssueRequest struct {
	UserID   int64  `json:"user_id"`
	CourseID int64  `json:"course_id"`
	AssetKey string `json:"asset_key"`
	TTL      int64  `json:"ttl_seconds"`
}

type IssueResponse struct {
	Token     string `json:"token"`
	ExpiresAt int64  `json:"expires_at"`
}

type VerifyResponse struct {
	Valid  bool   `json:"valid"`
	Claims Claims `json:"claims"`
}

type Server struct {
	internalKey []byte
	signingKey  []byte
}

func main() {
	internal := os.Getenv("MEDIA_INTERNAL_KEY")
	signing := os.Getenv("MEDIA_SIGNING_KEY")
	if len(internal) < 32 || len(signing) != 32 {
		log.Fatal("MEDIA_INTERNAL_KEY must contain at least 32 bytes and MEDIA_SIGNING_KEY must be exactly 32 bytes for AES-256-GCM")
	}
	s := &Server{internalKey: []byte(internal), signingKey: []byte(signing)}
	mux := http.NewServeMux()
	mux.HandleFunc("GET /health", s.health)
	mux.HandleFunc("POST /internal/v1/tickets", s.requireInternal(s.issueTicket))
	mux.HandleFunc("POST /internal/v1/tickets/verify", s.requireInternal(s.verifyTicket))
	addr := os.Getenv("MEDIA_LISTEN_ADDR")
	if addr == "" {
		addr = ":8080"
	}
	server := &http.Server{
		Addr:              addr,
		Handler:           securityHeaders(mux),
		ReadHeaderTimeout: 5 * time.Second,
		ReadTimeout:       10 * time.Second,
		WriteTimeout:      10 * time.Second,
		IdleTimeout:       60 * time.Second,
	}
	log.Printf("media ticket service listening on %s", addr)
	log.Fatal(server.ListenAndServe())
}

func securityHeaders(next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("X-Content-Type-Options", "nosniff")
		w.Header().Set("Cache-Control", "no-store")
		next.ServeHTTP(w, r)
	})
}

func (s *Server) health(w http.ResponseWriter, r *http.Request) {
	writeJSON(w, http.StatusOK, map[string]string{"status": "ok", "service": "eldaheha-media-tickets"})
}

func (s *Server) requireInternal(next http.HandlerFunc) http.HandlerFunc {
	return func(w http.ResponseWriter, r *http.Request) {
		provided := []byte(r.Header.Get("X-Internal-Key"))
		if len(provided) != len(s.internalKey) || !hmac.Equal(provided, s.internalKey) {
			writeError(w, http.StatusUnauthorized, "unauthorized")
			return
		}
		next(w, r)
	}
}

func (s *Server) issueTicket(w http.ResponseWriter, r *http.Request) {
	r.Body = http.MaxBytesReader(w, r.Body, 4096)
	var req IssueRequest
	decoder := json.NewDecoder(r.Body)
	decoder.DisallowUnknownFields()
	if err := decoder.Decode(&req); err != nil {
		writeError(w, http.StatusBadRequest, "invalid request")
		return
	}
	if req.UserID < 1 || req.CourseID < 1 || strings.TrimSpace(req.AssetKey) == "" || len(req.AssetKey) > 500 {
		writeError(w, http.StatusBadRequest, "invalid ticket claims")
		return
	}
	if req.TTL < 30 || req.TTL > 180 {
		writeError(w, http.StatusBadRequest, "ttl_seconds must be between 30 and 180")
		return
	}
	now := time.Now().UTC()
	id := make([]byte, 16)
	if _, err := rand.Read(id); err != nil {
		writeError(w, http.StatusInternalServerError, "ticket generation failed")
		return
	}
	claims := Claims{
		Subject: req.UserID, CourseID: req.CourseID, AssetKey: req.AssetKey,
		IssuedAt: now.Unix(), Expires: now.Add(time.Duration(req.TTL) * time.Second).Unix(),
		TokenID: hex.EncodeToString(id),
	}
	token, err := s.sign(claims)
	if err != nil {
		writeError(w, http.StatusInternalServerError, "ticket generation failed")
		return
	}
	writeJSON(w, http.StatusCreated, IssueResponse{Token: token, ExpiresAt: claims.Expires})
}

func (s *Server) verifyTicket(w http.ResponseWriter, r *http.Request) {
	r.Body = http.MaxBytesReader(w, r.Body, 4096)
	var body struct {
		Token string `json:"token"`
	}
	if err := json.NewDecoder(r.Body).Decode(&body); err != nil || body.Token == "" || len(body.Token) > 4096 {
		writeError(w, http.StatusBadRequest, "invalid token request")
		return
	}
	claims, err := s.verify(body.Token)
	if err != nil {
		writeError(w, http.StatusUnauthorized, "invalid or expired ticket")
		return
	}
	writeJSON(w, http.StatusOK, VerifyResponse{Valid: true, Claims: claims})
}

func (s *Server) aead() (cipher.AEAD, error) {
	block, err := aes.NewCipher(s.signingKey)
	if err != nil { return nil, err }
	return cipher.NewGCM(block)
}

func (s *Server) sign(claims Claims) (string, error) {
	payload, err := json.Marshal(claims)
	if err != nil { return "", err }
	aead, err := s.aead()
	if err != nil { return "", err }
	nonce := make([]byte, aead.NonceSize())
	if _, err := rand.Read(nonce); err != nil { return "", err }
	sealed := aead.Seal(nil, nonce, payload, []byte("ELDAHEHA-PLAYBACK-TICKET-v1"))
	combined := append(nonce, sealed...)
	return base64.RawURLEncoding.EncodeToString(combined), nil
}

func (s *Server) verify(token string) (Claims, error) {
	var claims Claims
	if len(token) > 4096 { return claims, errors.New("token too large") }
	combined, err := base64.RawURLEncoding.DecodeString(token)
	if err != nil { return claims, errors.New("malformed token") }
	aead, err := s.aead()
	if err != nil { return claims, err }
	if len(combined) < aead.NonceSize()+aead.Overhead() { return claims, errors.New("malformed token") }
	nonce, ciphertext := combined[:aead.NonceSize()], combined[aead.NonceSize():]
	payload, err := aead.Open(nil, nonce, ciphertext, []byte("ELDAHEHA-PLAYBACK-TICKET-v1"))
	if err != nil { return claims, errors.New("invalid ticket authentication") }
	if json.Unmarshal(payload, &claims) != nil { return claims, errors.New("invalid payload") }
	now := time.Now().Unix()
	if claims.Subject < 1 || claims.CourseID < 1 || claims.AssetKey == "" || claims.Expires <= now || claims.IssuedAt > now+30 || claims.Expires-claims.IssuedAt > 180 || claims.TokenID == "" {
		return Claims{}, errors.New("expired or invalid claims")
	}
	return claims, nil
}

func writeJSON(w http.ResponseWriter, status int, value any) {
	w.Header().Set("Content-Type", "application/json; charset=utf-8")
	w.WriteHeader(status)
	_ = json.NewEncoder(w).Encode(value)
}

func writeError(w http.ResponseWriter, status int, message string) {
	writeJSON(w, status, map[string]string{"detail": message})
}

