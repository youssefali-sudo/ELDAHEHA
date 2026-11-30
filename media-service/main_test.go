package main

import (
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
	"time"
)

func testServer() *Server {
	return &Server{internalKey: []byte(strings.Repeat("i", 40)), signingKey: []byte(strings.Repeat("s", 32))}
}

func TestTicketRoundTripAndExpiry(t *testing.T) {
	s := testServer()
	claims := Claims{Subject: 7, CourseID: 12, AssetKey: "private/course-12/lesson-2", IssuedAt: time.Now().Unix(), Expires: time.Now().Add(90*time.Second).Unix(), TokenID: "test-token"}
	token, err := s.sign(claims)
	if err != nil { t.Fatal(err) }
	got, err := s.verify(token)
	if err != nil { t.Fatal(err) }
	if got.Subject != claims.Subject || got.AssetKey != claims.AssetKey { t.Fatalf("unexpected claims: %+v", got) }
	claims.Expires = time.Now().Add(-time.Second).Unix()
	expired, _ := s.sign(claims)
	if _, err := s.verify(expired); err == nil { t.Fatal("expired ticket was accepted") }
}

func TestInternalAuthenticationRequired(t *testing.T) {
	s := testServer()
	handler := s.requireInternal(s.issueTicket)
	req := httptest.NewRequest(http.MethodPost, "/internal/v1/tickets", strings.NewReader("{}"))
	rec := httptest.NewRecorder()
	handler(rec, req)
	if rec.Code != http.StatusUnauthorized { t.Fatalf("got %d, want 401", rec.Code) }
}

func TestIssueTicketValidatesTTL(t *testing.T) {
	s := testServer()
	body, _ := json.Marshal(IssueRequest{UserID: 1, CourseID: 2, AssetKey: "asset", TTL: 900})
	req := httptest.NewRequest(http.MethodPost, "/internal/v1/tickets", strings.NewReader(string(body)))
	req.Header.Set("X-Internal-Key", strings.Repeat("i", 40))
	rec := httptest.NewRecorder()
	s.requireInternal(s.issueTicket)(rec, req)
	if rec.Code != http.StatusBadRequest { t.Fatalf("got %d, want 400", rec.Code) }
}
