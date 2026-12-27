package cavruntime

import (
	"encoding/json"
	"errors"
)

// Error is a call the runtime refused or that failed.
type Error struct {
	// Code is the runtime's error code, for instance MESH-E-NO-SPACE,
	// MESH-E-SOURCE-UNREACHABLE or MESH-E-CANCELLED.
	Code string
	// Message says what went wrong.
	Message string
	// Type is the error's type as the runtime gave it (often the same as Code).
	Type string
}

func (e *Error) Error() string { return e.Code + ": " + e.Message }

// Is makes errors.Is(err, ErrCancelled) true for a cancelled call.
func (e *Error) Is(target error) bool {
	t, ok := target.(*Error)
	return ok && t.Code == e.Code && t.Message == ""
}

// ErrCancelled matches, with errors.Is, a call that stopped because its
// context was done or a callback asked it to (MESH-E-CANCELLED).
var ErrCancelled = &Error{Code: "MESH-E-CANCELLED"}

// errorFromJSON is the error for what the runtime returned in err.
func errorFromJSON(text []byte) error {
	if len(text) == 0 {
		return &Error{Code: "MESH-E-UNKNOWN", Message: "the runtime failed without saying why"}
	}
	var body struct {
		Error *struct {
			Message string `json:"message"`
			Code    string `json:"code"`
			Type    string `json:"type"`
		} `json:"error"`
		Message string `json:"message"`
		Code    string `json:"code"`
		Type    string `json:"type"`
	}
	if err := json.Unmarshal(text, &body); err != nil {
		return &Error{Code: "MESH-E-UNKNOWN", Message: string(text)}
	}
	msg, code, typ := body.Message, body.Code, body.Type
	if body.Error != nil {
		msg, code, typ = body.Error.Message, body.Error.Code, body.Error.Type
	}
	if msg == "" {
		msg = string(text)
	}
	if code == "" {
		code = typ
	}
	if code == "" {
		code = "MESH-E-UNKNOWN"
	}
	if typ == "" {
		typ = code
	}
	return &Error{Code: code, Message: msg, Type: typ}
}

// IsCancelled reports whether err is a cancelled call.
func IsCancelled(err error) bool { return errors.Is(err, ErrCancelled) }
