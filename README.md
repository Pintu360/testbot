# Telegram Media Downloader Bot

A production-ready Telegram bot for downloading videos and audio from YouTube, Instagram, and other platforms. Built with **aiogram 3.x**, **yt-dlp**, and **SQLAlchemy 2.0 async**.

## Features

- **YouTube & Instagram** downloads with quality selection
- **Queue system** with priority for premium users
- **Progress tracking** with live updates
- **Rate limiting** per user (quota + concurrency)
- **Admin panel** with broadcast, user management, ban/premium
- **Settings** for language (en/ru) and default quality
- **Health check** endpoint for monitoring
- **Local Bot API** support for 2 GB uploads (vs 50 MB cloud limit)
- **Docker** ready with PostgreSQL and SQLite support

## Quick Start

### 1. Prerequisites

- Python 3.10+ or Docker
- Telegram Bot Token from [@BotFather](https://t.me/BotFather)
- Your Telegram user ID from [@userinfobot](https://t.me/userinfobot)

### 2. Installation

#### Docker (Recommended)

```bash
# Clone or extract the project
cd telegram-media-bot

# Copy environment template
cp bot/.env.example .env

# Edit .env with your bot token and admin ID
nano .env

# Start the bot (SQLite, no extra services)
docker-compose up -d

# Or with PostgreSQL (better for production)
docker-compose --profile postgres up -d

# Or with local Bot API for 2 GB uploads
docker-compose --profile local-api up -d
```

#### Manual Installation

```bash
# Install dependencies
pip install -r bot/requirements.txt

# Install FFmpeg (required by yt-dlp)
# Ubuntu/Debian:
sudo apt install ffmpeg
# macOS:
brew install ffmpeg

# Copy environment template
cp bot/.env.example .env

# Edit .env
nano .env

# Run the bot
python -m bot.main
```

## Configuration

Edit `.env` to configure the bot. Key variables:

### Telegram

```env
BOT_TOKEN=123456789:AAExampleTokenReplaceMeWithTheRealOne
ADMIN_IDS=123456789,987654321  # Comma separated
TELEGRAM_API_URL=              # Optional: http://telegram-bot-api:8081
MAX_UPLOAD_MB=50               # Cloud Bot API limit
PREMIUM_MAX_UPLOAD_MB=50       # Same as above unless using local API
```

### Database

```env
# SQLite (default, zero setup):
DATABASE_URL=sqlite+aiosqlite:///data/bot.db

# PostgreSQL (uncomment to use):
# DATABASE_URL=postgresql+asyncpg://bot:botpassword@postgres:5432/botdb
```

### Limits and Queue

```env
RATE_LIMIT_FREE=10                    # Free users: 10 downloads per hour
RATE_LIMIT_WINDOW_MINUTES=60
WORKER_COUNT=3                        # Parallel download workers
QUEUE_MAX_SIZE=500
MAX_USER_CONCURRENT_FREE=1            # Free: 1 job at a time
MAX_USER_CONCURRENT_PREMIUM=3         # Premium: 3 jobs at a time
MAX_DURATION_MINUTES=180              # Max 3 hours per video
MAX_PLAYLIST_ITEMS=10
```

### yt-dlp

```env
COOKIES_FILE=cookies.txt              # For age/region restricted content
PROXY=                                # Optional: socks5://host:1080
PREFER_H264=false                     # Force H.264 for better Telegram compatibility
AUDIO_BITRATE=320                     # MP3 bitrate in kbps
```

### Logging

```env
LOG_LEVEL=INFO
LOG_FILE=logs/bot.log
HEALTH_ENABLED=true                   # HTTP health check endpoint
HEALTH_HOST=0.0.0.0
HEALTH_PORT=8080
```

## Cookies (Optional)

For age-restricted or private content:

1. Install a browser extension like [Get cookies.txt LOCALLY](https://chrome.google.com/webstore/detail/get-cookiestxt-locally/cclelndahbckbenkjhflpdbgdldlbecc)
2. Log into YouTube or Instagram
3. Export cookies as `cookies.txt` (Netscape format)
4. Place the file in the bot directory
5. Set `COOKIES_FILE=cookies.txt` in `.env`

## Docker Compose Profiles

The `docker-compose.yml` includes optional services:

```bash
# Default: bot only with SQLite
docker-compose up -d

# With PostgreSQL
docker-compose --profile postgres up -d

# With local Bot API (2 GB uploads)
docker-compose --profile local-api up -d

# Both PostgreSQL and local API
docker-compose --profile postgres --profile local-api up -d
```

For local Bot API, add to `.env`:

```env
TELEGRAM_API_ID=12345678              # From https://my.telegram.org
TELEGRAM_API_HASH=abcdef123456789
TELEGRAM_API_URL=http://telegram-bot-api:8081
MAX_UPLOAD_MB=2000
PREMIUM_MAX_UPLOAD_MB=2000
```

## Bot Commands

### User Commands

- `/start` - Welcome message and bot introduction
- `/help` - How to use the bot
- `/about` - About this bot and credits
- `/settings` - Change language and default quality
- `/stats` - Your download statistics
- `/history` - Recent downloads (last 20)
- `/ping` - Check bot health and queue status
- `/cancel` - Stop all your queued or running downloads
- `/id` - Show your Telegram user ID

### Admin Commands

- `/admin` - Global dashboard with stats
- `/users` - List recent users (status icons: 🚫 banned, 💎 premium, ✅ active)
- `/logs` - Tail the log file
- `/errors` - Recent error entries from database
- `/ban <user_id> [reason]` - Ban a user (cannot ban admins)
- `/unban <user_id>` - Remove ban
- `/premium <user_id> [days]` - Grant premium (0 days = revoke, omit = unlimited)
- `/broadcast <message>` - Send message to all non-banned users (with confirmation)

## Usage

1. Send a YouTube or Instagram link to the bot
2. Select video quality or audio-only
3. Confirm the download
4. Wait for progress updates
5. Receive the file via Telegram

The bot shows:
- Video title, duration, uploader
- Estimated file size per quality
- Live progress bar during download
- ETA and speed

## Health Check

When `HEALTH_ENABLED=true`, a simple HTTP server runs on `HEALTH_PORT` (default 8080):

```bash
curl http://localhost:8080/health
```

Returns JSON with:
- Bot status
- Database connection
- Queue size
- Cache usage
- Worker count

Use this endpoint for Docker health checks or monitoring systems.

## Monitoring Logs

```bash
# Docker
docker-compose logs -f bot

# Manual
tail -f logs/bot.log
```

## Backup

### SQLite

```bash
# Docker
docker cp media-bot:/app/data/bot.db ./backup.db

# Manual
cp data/bot.db backup.db
```

### PostgreSQL

```bash
docker exec media-bot-db pg_dump -U bot botdb > backup.sql
```

## Troubleshooting

### "This video is not available"

- Check if the video is region-locked or age-restricted
- Add `cookies.txt` (see Cookies section)
- Set `PROXY` in `.env` if needed

### "File too large to upload"

- Use lower quality (720p instead of 1080p)
- Enable local Bot API for 2 GB limit:
  ```bash
  docker-compose --profile local-api up -d
  ```
  Then update `.env`:
  ```env
  TELEGRAM_API_URL=http://telegram-bot-api:8081
  MAX_UPLOAD_MB=2000
  ```

### "Download failed" or extractors break

yt-dlp extractors change frequently. Update it:

```bash
# Docker: rebuild the image
docker-compose build --no-cache bot
docker-compose up -d

# Manual
pip install -U yt-dlp
```

### Bot doesn't respond

- Check logs: `docker-compose logs -f bot`
- Verify `BOT_TOKEN` in `.env`
- Ensure `/start` command was sent
- Check health endpoint: `curl http://localhost:8080/health`

## Development

### Project Structure

```
bot/
├── main.py                 # Entry point (bootstrap, dispatcher, shutdown)
├── config.py               # Settings (pydantic-settings + dotenv)
├── database/
│   ├── session.py          # Async engine + session factory
│   ├── models.py           # Tables (User, Download, ErrorLog)
│   ├── users.py            # User repository
│   └── downloads.py        # Download + error-log repository
├── downloader/
│   ├── engine.py           # yt-dlp facade (thread pool bridge)
│   ├── youtube.py          # YouTube format selection
│   ├── instagram.py        # Instagram extraction
│   ├── formats.py          # Quality enum + format strings
│   ├── progress.py         # Thread-safe progress reporting
│   ├── models.py           # MediaInfo, DownloadResult
│   ├── exceptions.py       # Typed errors with i18n keys
│   └── ydl_errors.py       # yt-dlp error message mapping
├── handlers/
│   ├── __init__.py         # Router registration (order matters)
│   ├── commands.py         # /start /help /about /ping /stats /history /cancel /id
│   ├── links.py            # URL detection + preview card
│   ├── download.py         # Quality selection callbacks
│   ├── settings.py         # /settings (language, default quality)
│   ├── admin.py            # /admin /users /ban /premium /broadcast /logs /errors
│   └── errors.py           # Global error handler
├── keyboards/
│   ├── callbacks.py        # CallbackData factories
│   └── inline.py           # Inline keyboard builders
├── middlewares/
│   ├── database.py         # Injects session + user
│   ├── access.py           # Ban check, admin flag, i18n
│   └── throttling.py       # Per-user flood control
├── services/
│   ├── queue.py            # Priority queue (premium first)
│   ├── download_service.py # Job processor (engine + uploader)
│   ├── uploader.py         # File sender with progress
│   ├── link_cache.py       # Opaque tokens (callback_data 64-byte limit)
│   ├── rate_limit.py       # Quota windows
│   ├── stats.py            # Stats + concurrency caps
│   ├── broadcast.py        # Admin broadcast (paced)
│   ├── cleanup.py          # Cache + temp-file eviction
│   └── health.py           # HTTP health endpoint
└── utils/
    ├── i18n.py             # Translator with en fallback
    ├── locales/en.py       # English strings (88 keys)
    ├── locales/ru.py       # Russian strings (88 keys)
    ├── urls.py             # Host allowlist + URL parsing
    ├── filters.py          # HasSupportedUrl, IsAdmin
    ├── formatting.py       # Human sizes, speeds, durations
    ├── ffmpeg.py           # Metadata / thumbnail embedding
    ├── files.py            # CacheManager
    ├── loading.py          # Spinner animation
    ├── logger.py           # Rotating log setup
    └── net.py              # aiohttp session, connectivity check
```

### Running Tests

No test suite is included yet. Static verification:

```bash
# Byte-compile all .py files
python -m py_compile bot/**/*.py

# Check imports with mypy (if installed)
mypy bot/ --ignore-missing-imports
```

### Adding a New Language

1. Copy `bot/utils/locales/en.py` to `bot/utils/locales/<code>.py`
2. Translate every value in the `MESSAGES` dict (keep the keys and `{placeholders}` identical)
3. Register it in `bot/utils/i18n.py`:
   ```python
   from bot.utils.locales import en as _en, ru as _ru, es as _es

   LOCALES = {"en": _en.MESSAGES, "ru": _ru.MESSAGES, "es": _es.MESSAGES}
   LANGUAGE_NAMES = {"en": "English", "ru": "Русский", "es": "Español"}
   ```

Missing keys fall back to English automatically, so a partial translation is safe.
`Translator.missing_keys("es")` lists what still needs work.

## Credits

- [aiogram](https://github.com/aiogram/aiogram) - Modern async Telegram bot framework
- [yt-dlp](https://github.com/yt-dlp/yt-dlp) - Universal media downloader
- [SQLAlchemy](https://github.com/sqlalchemy/sqlalchemy) - Python ORM
- [FFmpeg](https://ffmpeg.org/) - Media processing (required by yt-dlp)

## License

MIT License. See `LICENSE` file for details.

## Support

- Report bugs: Open an issue
- Questions: Start a discussion
- Security issues: Contact admins directly

---

Built with ❤️ using Python, aiogram, and yt-dlp.
