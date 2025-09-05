# "Could not decode Create event" — Issue Summary for AI Consultation

## What you see in logs

- **WebSocket** correctly detects Pump.fun Create events (logs contain `Instruction: CreateV2`, `Create`, `CreateIdempotent`).
- **Ingest service** fetches the transaction from Helius and calls the decoder.
- **Decoder** returns `None`, so you get:
  - `WARNING - Could not decode Create event: <signature>... (logs with 'Create': ['Program log: Instruction: CreateV2', ...])`
  - `INFO - Create event detected: <mint>...` (next event, same failure).

So: **Create events are detected, but decoding fails** — no token is ingested.

---

## Root cause (in this codebase)

1. **Detection**  
   The WebSocket / log parser correctly identifies a **Create**-type instruction (CreateV2, Create, CreateIdempotent).

2. **Transaction parsing**  
   `PumpfunDecoder.decode_transaction()` → `_extract_create_from_transaction()` correctly:
   - Finds the Pump.fun instruction in the transaction (or inner instructions).
   - Accepts **both** legacy `Create` and **CreateV2** discriminators (first 8 bytes of instruction data).

3. **Instruction decoding**  
   `decode_create_instruction(instruction_data, accounts)` was only accepting the **legacy Create** discriminator:
   - It did: `if discriminator != CREATE_DISCRIMINATOR: return None`
   - So when the on-chain instruction is **CreateV2** (different 8-byte discriminator), it always returned `None`.
   - Result: ingest sees “Create” in logs, finds the instruction, but the inner decode step rejects it → “Could not decode Create event”.

So the bug was: **CreateV2 (and any other create variant with a different discriminator) was accepted in the “find instruction” step but rejected in the “decode instruction” step.**

---

## Fix applied in this repo

In `app/pumpfun/decoder.py`, in `decode_create_instruction()`:

- **Before:**  
  `if discriminator != CREATE_DISCRIMINATOR: return None`
- **After:**  
  `if discriminator not in (CREATE_DISCRIMINATOR, CREATE_V2_DISCRIMINATOR): return None`

CreateV2 uses the same Borsh layout (name, symbol, uri) and same account indices as the legacy Create in this codebase, so no other decoder changes were required.

---

## If you see the same symptom in another codebase

Look for:

1. **Two-stage decode:**  
   - Stage 1: “Is this a Create?” (logs or instruction presence).  
   - Stage 2: “Decode instruction data (discriminator + args + accounts).”

2. **Discriminator check in stage 2:**  
   If stage 2 only allows the **legacy Create** discriminator (e.g. `181ec828051c0777`), **CreateV2** (e.g. `d6904cec5f8b31b4`) will be rejected and you get “could not decode Create event” even though the tx is a valid Create.

3. **Pump.fun discriminators (Anchor style):**
   - Legacy Create: `181ec828051c0777` (sha256 of "global:Create"[0:8]).
   - CreateV2: `d6904cec5f8b31b4` (sha256 of "global:CreateV2"[0:8]).

4. **CreateIdempotent:**  
   Logs may also show `CreateIdempotent`; it may be a separate instruction name with its own discriminator. If your decoder only handles Create/CreateV2, add support for CreateIdempotent’s discriminator and account/args layout if needed.

---

## Files involved (this repo)

- `app/pumpfun/services/ingest_service.py` — calls `PumpfunDecoder.decode_transaction()`, logs “Could not decode Create event” when result is not `CreateEventData`.
- `app/pumpfun/decoder.py` — `decode_transaction()` → `_extract_create_from_transaction()` → `decode_create_instruction()`; the strict discriminator check was in `decode_create_instruction()`.
- `app/pumpfun/constants.py` — `CREATE_DISCRIMINATOR`, `CREATE_V2_DISCRIMINATOR`, `CREATE_ACCOUNTS`, log patterns.

You can remove this file after sharing; it’s only for explanation.
