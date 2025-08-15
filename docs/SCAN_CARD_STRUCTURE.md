# Scan Card Structure — Degen Terminal Standard

All scan pages (photo caption, text result, detail views) follow this hierarchy for consistent visual identity and F-pattern scannability.

---

## 1. Section Order (Top → Bottom)

### Photo caption (initial scan card)

The **photo caption** uses this order (no standalone KeroScore block at top):

| Order | Section        | Anchor | Purpose |
|-------|----------------|--------|---------|
| 1     | **Header**     | 🛡️     | KERO INTEL: $SYMBOL ┃ age + contract address |
| 2     | **Market**     | 📊     | MC, Liq, Price, 1h, Vol, B/S, Source, Bonding progress |
| 3     | **Detector**   | 🛡️     | Insider, Snipers, Bundled, Dev, Top10 |
| 4     | **Social Pulse** | 🌐   | Links (𝕏, 💬, Web), Vibe, Pulse (future: Twitter API, overall social/market pulse) |
| 5     | **Footer**     | 🔥     | Brand / actions (e.g. @KeroScanner) |

KeroScore (0–100, SAFE/CAUTION/HIGH RISK) is shown inside **Security/Detector** or in detail views, not as a separate block at the top of the caption.

### General hierarchy (detail views, text result)

| Order | Section       | Anchor | Purpose |
|-------|---------------|--------|---------|
| 1     | **KeroScore** | 🛡️     | Optional: Yes/No signal (0–100). SAFE / CAUTION / HIGH RISK (DYOR). |
| 2     | **Hero**      | 👤     | Name, Symbol, MC, Age — "Is this big enough to care?" |
| 3     | **Security HUD** | 🛡️ (sub) | Revoked Auth, LP Lock, Top 10%, Dev %, Snipers, Bundled |
| 4     | **Bonding / Clusters** | 📊 | Bonding curve progress bar (Pump) or N/A; Shadow supply / bundled count |
| 5     | **Pulse**     | 🔥     | Velocity, Buy/Sell ratio, Volume — "Is it moving now?" |
| 6     | **Socials / Social Pulse** | 🔗 / 🌐 | Web, X, TG; Vibe; Pulse (overall social/market when wired) |
| 7     | **Actions**   | └      | Chart, DEX, Bubble (and optional QR in image) |

Detail views (Holders, Security, Market, Social, First Buyers) keep the same section anchors where applicable and add a **Back** action.

---

## 2. KeroScore — Always First

- **Format:**
  ```
  KeroScore: 🟢 SAFE (DYOR)
  [▰▰▰▰▰▰▰▰▱▱]
  ```
- **Bar:** 10 chars; `▰` filled, `▱` empty. More filled = better (0–100). Use `kero_score_bar(score)`.
- **Label:** SAFE (≥70) / CAUTION (40–69) / HIGH RISK (<40).
- **Emoji:** 🟢 SAFE, 🟡 CAUTION, 🔴 HIGH RISK. Use `kero_score_emoji(score)`.
- **(DYOR)** always shown after the label.

---

## 3. Hero

- **Line 1:** `👤 Name ($SYMBOL) Age`  (e.g. `👤 Pepe ($PEPE) 2h`)
- **Line 2:** Full contract address `<code>...</code>`
- Optional: MC in Hero line for compact view (e.g. `MC: $1.2M`).

---

## 4. Security HUD

- **Contract:** NoMint ✅/❌, NoFreeze ✅/❌, Immutable ✅
- **Dev:** Balance % (✅/🟡/🔴), SOL balance; SOLD / DEAD if applicable
- **Snipers:** Block 0 count & % (incl. creator note), Left %
- **Bundled / Shadow supply:** Bundled wallet count & % (cluster risk)
- **Top 10:** Concentration %

Use `┃` or `├` for sub-items. Emoji: 🟢🟡🔴 for levels.

---

## 5. Bonding & Clusters (Pump / Solana)

- **Bonding progress:** `[||||||||--] 82%` → Raydium (or "Graduated")
- **Shadow supply / clusters:** "Bundled: 3 wallets (12%)" or "Clusters: NONE"
- **Fresh wallets (24h):** "Fresh (Top 20): 5/20 (25%)" — spike = bot farm / marketing flag

---

## 6. Pulse

- **Velocity:** New buyers 24h (e.g. `🔥 +42 New Buyers`)
- **Buy/Sell:** Ratio and count (e.g. `B/S: 120/80 (60% Buys)`)
- **Volume:** 24h vol
- **Timeframe highlight:** Optional `⟦ 1m: +12% ⟧` for high-impact TF

---

## 7. Socials & Social Pulse (🌐)

- **Links:** Web ✅/❌, 𝕏 (Active/—), 💬 (N Members / Active / —). If none: show (—), never blank.
- **Social Pulse section (photo caption):**
  - **Links line:** 𝕏, 💬, 🌐 Web — status or member count when available (e.g. `telegram_members`).
  - **Vibe:** e.g. 🔥 TRENDING when `unique_wallets_24h` indicates activity; otherwise —.
  - **Pulse:** Placeholder for **overall social/market pulse** (future: Twitter API + aggregated signal). Shown as — until wired.
- **Future:** Twitter API (e.g. "X (Post 2m ago) ✅" vs "X (No posts) ⚠️"); overall social pulse score or label for the card.

---

## 8. Visual Conventions

### Separators
- **Light:** `┈` dotted line between logical groups (optional)
- **Data column:** `┃` or `├` `└` tree for sub-items
- **Between sections:** blank line + section anchor (emoji)

### Progressive bar
- **Low/Med/High risk:** `[■■■■■□□□□□]` — 10 chars, block `■` filled, `□` empty
- **Bonding:** `[||||||||--]` — same idea with `|` and `-`

### Status
- 🟢 Safe / Low risk  
- 🟡 Caution / Medium  
- 🔴 High risk  
- 🚨 Critical  
- 🔫 Snipers  
- 🛡️ Security  
- 🔥 Heat / Velocity  

### Categorical grades (optional, for "small box")
- **S** Security, **M** Market, **H** Holders
- Example: `S: A+ | M: B- | H: C` (large letters, one line)

---

## 9. Detail Sub-Pages

When user taps **Holders**, **Security**, **Market**, **Social**, **First Buyers**:

- **Replace** (or reply with) full detail content.
- **Header:** Same Hero line (Name, Symbol) + section title (e.g. "👥 HOLDERS").
- **Body:** Section-specific (see existing format_holders_detail, format_security_detail, etc.).
- **Footer:** "Back" to main card; optional "Shadow Supply" / "Holder Cluster" deep-dive buttons later.

---

## 10. Implementation Notes

- **Shared layout:** `bot/formatters/scan_layout.py` — section order, `risk_bar()`, `bonding_bar()`, `grade_letter()`, separators.
- **Caption:** `scan_caption.py` — photo caption order: KERO INTEL header → 📊 Market (tree) → 🛡️ Detector (tree) → 🌐 Social Pulse (Links + Vibe + Pulse) → 🔥 footer. Fallback uses same structure.
- **Text result:** `scan_result.py` — same order for consistency.
- **Detail formatters:** Keep current content; ensure "NONE" for empty socials and same emoji/bar conventions.

---

## 11. Optional: “Invisible Link” — sendMessage + Link Preview (4K chars)

Instead of `sendPhoto` + caption (1024 char limit), you can send a **text message** whose first link is the card image URL. Telegram shows that URL as a **link preview** above the text, so you get one card image + up to **4096 characters** of body.

### Does it still work?

**Yes.** The Bot API still generates a link preview for the **first** URL in a `sendMessage` text. Putting the image URL first (with invisible or zero-width link text) produces an image preview above the body. Control preview via `link_preview_options` (e.g. `show_above_text: true`).

### What it looks like

1. **Top:** Link preview card — the image from your URL (and optional title/description if the URL is a webpage). Same “card above text” look as today.
2. **Below:** The message text. Start with an invisible link so the visible part is the KERO INTEL block, e.g.:
   - Invisible: `[ ](https://your-image-url.png)` or `<a href="https://...">\u200b</a>` (zero-width space).
   - Visible: `🛡️ KERO INTEL: $SYMBOL ┃ 9m` … rest of initial scan layout.
3. **Result:** One message with image on top and 4K chars of “Deeper Analysis” / full KERO INTEL under it.

### How to implement

1. **Host the card image at a public URL** — e.g. upload the generated card to your app’s static storage or a CDN and get a stable HTTPS URL. (Current flow sends the image as `InputMediaPhoto` bytes; for this flow you need a URL.)
2. **Send `sendMessage`** (not `sendPhoto`) with:
   - `text` = invisible link (image URL) + same KERO INTEL body you use for the caption today (can extend up to 4096 chars).
   - `parse_mode` = `"HTML"` (or Markdown), and **do not** disable link preview (omit `link_preview_options` or set `is_disabled: false`).
   - Optional: `link_preview_options: { "show_above_text": true }` so the preview stays above the text.
3. **Invisible link in HTML:** e.g. `<a href="https://your-card-image-url">\u200b</a>` (U+200B zero-width space) so the link is there but no visible text before “🛡️ KERO INTEL…”.

### Caveats

- Preview is for the **first** link only; other URLs in the body won’t get previews.
- Telegram caches previews; if the image URL changes, clients may show old preview until cache refreshes (e.g. @Webpagebot).
- You must expose the card image at a public HTTPS URL; no way to use in-memory bytes for this trick.
