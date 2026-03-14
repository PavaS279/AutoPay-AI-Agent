# Hosting + Form Fill Guide

## 1) Make Repository Public
1. Push this project to GitHub.
2. In GitHub: `Settings -> General -> Danger Zone -> Change repository visibility -> Public`.
3. Confirm secrets are not committed:
   - `backend/.env` must stay private (already ignored in `.gitignore`).
   - Rotate previously exposed AWS/Pine Labs credentials before publishing.

## 2) Free Hosting Recommendation

### Recommended stack
- Backend: Render (`free` web service)
- Frontend: Render (`free` static site) or GitHub Pages
- Docs: GitHub markdown file (public URL) or Google Doc (public link)

### Why this option
- Single deployment workflow from GitHub
- Works well for FastAPI + static frontend
- Good for hackathon demo with public URLs

## 3) Deploy on Render
1. Connect GitHub repo in Render.
2. Use `render.yaml` from repo root for blueprint deploy.
3. Set backend env vars in Render dashboard:
   - `PINELABS_CLIENT_ID`
   - `PINELABS_CLIENT_SECRET`
   - `SERPAPI_API_KEY` (optional but recommended for live search)
   - `AWS_ACCESS_KEY_ID`
   - `AWS_SECRET_ACCESS_KEY`
   - `AWS_SESSION_TOKEN` (if temporary credentials)
   - `CORS_ORIGINS` (include frontend URL)
4. After backend URL is created, update `frontend/config.js`:
   - `apiBase: "https://<your-backend-url>"`
5. Redeploy frontend static site.

## 4) Fill Submission Form Fields

### Field: Repository Link
Use:
`https://github.com/<your-username>/autopay-ai-agent`

### Field: Demo Link
Use frontend public URL:
`https://<your-frontend-domain>`

### Field: Link to doc explaining problem, approach, solution
Use this file URL after pushing public:
`https://github.com/<your-username>/autopay-ai-agent/blob/main/docs/submission/HACKATHON_SUBMISSION_DOC.md`

Alternative: publish same content as a public Google Doc and paste that URL.

## 5) Optional: Direct API demo link
- Backend health check:
`https://<your-backend-domain>/health`
