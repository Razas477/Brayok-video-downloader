# Prayok Video Downloader deployment

Vercel Free can host the Prayok interface, but yt-dlp downloads need a persistent backend with ffmpeg.

## Deploy the interface

Set the Vercel Root Directory to `static`. Deploy the project, then add `Prayok.site` in Vercel's Domains settings and configure the DNS records shown by Vercel.

## Deploy the backend

Deploy the Python project to a persistent host that supports Python and ffmpeg. Set the start command to:

```text
uvicorn main:app --host 0.0.0.0 --port $PORT
```

The backend needs Python 3.10+, ffmpeg, Node.js, and `requirements.txt`.

## YouTube bot-check protection

For local use, export your signed-in browser cookies to a Netscape-format file:

```text
YOUTUBE_COOKIES_FILE=C:\path\to\cookies.txt
```

Restart the backend after setting the variable. Alternatively, read cookies directly from a supported local browser:

```text
YOUTUBE_COOKIES_FROM_BROWSER=chrome
```

Supported browser names include `chrome`, `edge`, `firefox`, `brave`, `chromium`, `opera`, `vivaldi`, and `safari`.
Do not commit the cookies file or environment values to GitHub. On a hosted backend, use an encrypted environment secret and a cookie file prepared from an account that is permitted to access the videos.

## Connect the frontend

Set the backend URL for testing in browser developer tools:

```javascript
localStorage.setItem("prayok_backend", "https://your-backend-host.example");
location.reload();
```

For production, set `meta name="backend-url" content="https://your-backend-host.example"` in `static/index.html`.
