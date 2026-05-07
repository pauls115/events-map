# Google Sheets Integration — Setup Guide

## Overview

The Special Events Hub connects directly to the Google Sheets events calendar via a Google Apps Script middleman API. This enables live, bi-directional sync — events can be read, added, edited, and deleted from the tool, and changes reflect instantly in the spreadsheet.

## Architecture

```
Google Sheets (Events Calendar)
        ↕
Google Apps Script (custom API, deployed as web app)
        ↕  ← JSONP (via <script> tags, bypasses CORS/SSO)
Special Events Hub (forecaster.html, runs on localhost)
```

## Why JSONP Instead of Fetch

The spreadsheet is behind the company's **Okta SSO**. Normal `fetch()` from `localhost` fails because:

- It's cross-origin (`localhost` → `script.google.com`)
- Okta SSO redirects block cross-origin requests
- Google Apps Script with "Anyone within your organization" access requires authentication cookies

**JSONP** works because `<script>` tags follow all HTTP redirects (including SSO) and send cookies automatically — just like opening a URL directly in the browser.

## Setup Steps

### 1. Open Apps Script

1. Open the Special Events Google Sheet
2. Go to **Extensions → Apps Script**

### 2. Paste the Script

Replace the contents of `Code.gs` with:

```javascript
const SHEET_GID = 2134882400;

function getSheet() {
  const ss = SpreadsheetApp.getActiveSpreadsheet();
  const sheets = ss.getSheets();
  for (const s of sheets) {
    if (s.getSheetId() === SHEET_GID) return s;
  }
  return ss.getSheets()[0];
}

function doGet(e) {
  const callback = e.parameter.callback;
  const action = e.parameter.action || 'read';
  const sheet = getSheet();
  var result;

  if (action === 'read') {
    const data = sheet.getDataRange().getValues();
    const headers = data[0];
    const rows = data.slice(1).map((row, i) => {
      const obj = { _row: i + 2 };
      headers.forEach((h, j) => { obj[h] = row[j]; });
      return obj;
    });
    result = { headers: headers, rows: rows };

  } else if (action === 'append') {
    const data = JSON.parse(e.parameter.payload || '{}');
    const headers = sheet.getRange(1, 1, 1, sheet.getLastColumn()).getValues()[0];
    const newRow = headers.map(h => data[h] || '');
    sheet.appendRow(newRow);
    result = { success: true, action: 'append' };

  } else if (action === 'update') {
    const rowNum = parseInt(e.parameter.row);
    const data = JSON.parse(e.parameter.payload || '{}');
    const headers = sheet.getRange(1, 1, 1, sheet.getLastColumn()).getValues()[0];
    headers.forEach((h, j) => {
      if (data[h] !== undefined) {
        sheet.getRange(rowNum, j + 1).setValue(data[h]);
      }
    });
    result = { success: true, action: 'update', row: rowNum };

  } else if (action === 'delete') {
    const rowNum = parseInt(e.parameter.row);
    sheet.deleteRow(rowNum);
    result = { success: true, action: 'delete', row: rowNum };

  } else {
    result = { error: 'Unknown action' };
  }

  var json = JSON.stringify(result);
  if (callback) {
    return ContentService.createTextOutput(callback + '(' + json + ')')
      .setMimeType(ContentService.MimeType.JAVASCRIPT);
  }
  return ContentService.createTextOutput(json)
    .setMimeType(ContentService.MimeType.JSON);
}

function doPost(e) {
  var params = { parameter: {} };
  var body = JSON.parse(e.postData.contents);
  params.parameter.action = body.action;
  if (body.data) params.parameter.payload = JSON.stringify(body.data);
  if (body.row) params.parameter.row = String(body.row);
  return doGet(params);
}
```

### 3. Save and Deploy

1. Press **Cmd+S** (or Ctrl+S) to save
2. Click **Deploy → New deployment**
3. Click the gear icon → select **Web app**
4. Configure:
   - **Description**: Events API
   - **Execute as**: Me
   - **Who has access**: Anyone within your organization
5. Click **Deploy**
6. Copy the **Web app URL**

### 4. Update the Tool

In `forecaster.html`, update the `SHEETS_API` constant with the new URL:

```javascript
const SHEETS_API = 'https://script.google.com/a/macros/wolt.com/s/YOUR_NEW_URL/exec';
```

## API Endpoints

All actions go through the same URL via GET parameters:

| Action | Parameters | Description |
|--------|-----------|-------------|
| Read   | `?action=read` | Returns all rows as JSON |
| Append | `?action=append&payload={...}` | Adds a new row at the bottom |
| Update | `?action=update&row=5&payload={...}` | Updates specific cells in row 5 |
| Delete | `?action=delete&row=5` | Deletes row 5 |

All endpoints accept an optional `callback` parameter for JSONP responses.

## In the Tool

- **Green badge** "Live from Google Sheets" → connection is active
- **Orange badge** "CSV (read-only)" → JSONP failed, using local CSV fallback
- Events are loaded on login via `loadEvents()` → JSONP call → falls back to `/api/events` CSV
- Add/Edit/Delete go through JSONP to the Apps Script

## Troubleshooting

| Problem | Cause | Fix |
|---------|-------|-----|
| Badge shows "CSV (read-only)" | Google/Okta session expired | Log in to any Google service in the same browser, then reload the tool |
| "JSONP timeout" in console | Apps Script URL unreachable | Check deployment is still active: Apps Script → Deploy → Manage deployments |
| Changes not appearing in sheet | Script needs re-deployment | After editing the script: Deploy → Manage deployments → Edit → New version → Deploy |
| New events appear at bottom of sheet | `appendRow` adds to the end | Manually drag the row to the correct position in the spreadsheet |

## Key Files

- **`events-map/forecaster.html`** — Contains the JSONP client, calendar view, and CRUD forms
- **`events-map/app.py`** — Contains the `/api/events` CSV fallback endpoint
- **Google Apps Script** — Accessible via Extensions → Apps Script in the spreadsheet
