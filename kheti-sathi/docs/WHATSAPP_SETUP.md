# WhatsApp Setup

## Meta Developer App

1. **Manual:** Create or select a Meta Developer app.
2. **Manual:** Add the WhatsApp product to the app.
3. **Manual:** Configure a test phone number or connect a verified business number.
4. **Manual:** Complete Meta business verification before using a production number.
5. **Manual:** Create or copy a WhatsApp access token and set `WHATSAPP_TOKEN`.
6. **Manual:** Copy the phone number ID and set `WHATSAPP_PHONE_NUMBER_ID`.
7. **Manual:** Set `WHATSAPP_VERIFY_TOKEN` to a private random value.

## Webhook

1. **Manual:** Run `uvicorn kheti_sathi.web.app:app --host 0.0.0.0 --port 8000`.
2. **Manual:** Run `ngrok http 8000` and copy the HTTPS forwarding URL.
3. **Manual:** In the Meta app, set the callback URL to `<ngrok-url>/webhook`.
4. **Manual:** Set the verification token to the same value as `WHATSAPP_VERIFY_TOKEN`.
5. **Manual:** Subscribe to WhatsApp message events.

## Template

Create a template with the name `kheti_morning_alert` and body placeholders:

- `{{1}}` farmer name
- `{{2}}` weather summary
- `{{3}}` price summary

**Manual:** Submit this template for Meta review. Wait for approval before sending it.

Meta API version and exact endpoint behavior must be verified against the Meta app. The implementation currently uses Graph API `v23.0`.

## Messaging Rules

- User-initiated replies may use the 24-hour customer service window.
- Outside that window, use approved templates only.
- Respect opt-in and opt-out status before every send.
- Do not send chemical doses or pesticide names through templates or text replies.
