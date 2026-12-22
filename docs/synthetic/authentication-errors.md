# Synthetic Demonstration Document

## Authentication Errors

This fictional runbook is demonstration content for OpsPilot. It does not describe a real company or production system.

### Expired or rejected tokens

For an expired access token, verify token expiry and clock synchronization, then use the documented refresh flow. For an invalid signature, verify the expected signing key and algorithm against the issuer configuration. A wrong issuer or audience commonly causes a valid token to be rejected by the wrong service.

### Troubleshooting safely

Compare the token issuer, audience, expiry, and key identifier with service configuration. Never paste bearer tokens, refresh tokens, passwords, or signing secrets into incident records or logs. Record only the sanitized error code, request ID, and relevant configuration version.

### Common checks

- Confirm the identity provider and API agree on issuer and audience.
- Check key rotation and key-cache refresh behavior.
- Verify system clocks use a reliable time source.
- Review recent authentication configuration changes.
