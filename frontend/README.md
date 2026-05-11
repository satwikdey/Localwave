# Localwave Frontend

This folder contains the Next.js/React frontend for Localwave.

## Run

```powershell
npm install
npm run dev
```

Open `http://127.0.0.1:3000`.

The frontend expects the FastAPI backend at `http://127.0.0.1:8000`.

To override it:

```powershell
$env:NEXT_PUBLIC_API_BASE="http://127.0.0.1:8000"
npm run dev
```

## Scripts

```powershell
npm run lint
npm run build
npm run start
```
