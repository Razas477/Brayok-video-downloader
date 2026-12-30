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

## Connect the frontend

Set the backend URL for testing in browser developer tools:

```javascript
localStorage.setItem("prayok_backend", "https://your-backend-host.example");
location.reload();
```

For production, set `meta name="backend-url" content="https://your-backend-host.example"` in `static/index.html`.
