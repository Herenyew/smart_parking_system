# 🚀 UAEU Smart Parking App - Deployment Guide

> **Historical frontend-only deployment guide.** Follow the [current full-stack README](../../README.md) instead. Static hosting alone cannot serve the account and booking APIs. The local Python server is not suitable for public production hosting as-is.

---

## ⚡ FASTEST OPTION: Deploy to Netlify (2 minutes)

### Option A: Direct Deploy from Figma Make
1. **Export your project** from Figma Make
2. Go to [Netlify Drop](https://app.netlify.com/drop)
3. **Drag and drop** your project folder
4. Your app is live! 🎉

### Option B: Deploy from GitHub
1. Push your code to GitHub
2. Go to [Netlify](https://app.netlify.com)
3. Click "Add new site" → "Import an existing project"
4. Connect your GitHub repository
5. Netlify auto-detects settings (or use these):
   - **Build command:** `npm run build`
   - **Publish directory:** `dist`
6. Click "Deploy site"
7. Done! Your app is live at `https://your-site-name.netlify.app`

**Add Google Maps API Key:**
- In Netlify dashboard → Site settings → Environment variables
- Add: `VITE_GOOGLE_MAPS_API_KEY` = `your-api-key-here`
- Redeploy the site

---

## 🔷 Deploy to Vercel

1. Push your code to GitHub
2. Go to [Vercel](https://vercel.com)
3. Click "Add New" → "Project"
4. Import your GitHub repository
5. Vercel auto-detects settings
6. Click "Deploy"
7. Live at `https://your-app.vercel.app`

**Add Google Maps API Key:**
- In Vercel dashboard → Settings → Environment Variables
- Add: `VITE_GOOGLE_MAPS_API_KEY` = `your-api-key-here`
- Redeploy

---

## 🌐 Deploy to GitHub Pages

1. Install GitHub Pages package:
   ```bash
   npm install --save-dev gh-pages
   ```

2. Add to `package.json`:
   ```json
   {
     "homepage": "https://yourusername.github.io/uaeu-parking",
     "scripts": {
       "predeploy": "npm run build",
       "deploy": "gh-pages -d dist"
     }
   }
   ```

3. Deploy:
   ```bash
   npm run deploy
   ```

4. Enable GitHub Pages in repo settings → Pages → Source: gh-pages branch

---

## 🔧 Other Hosting Options

### AWS Amplify
1. Push code to GitHub
2. Go to AWS Amplify Console
3. Connect repository and deploy

### Firebase Hosting
```bash
npm install -g firebase-tools
firebase login
firebase init hosting
firebase deploy
```

### Azure Static Web Apps
1. Go to Azure Portal
2. Create Static Web App
3. Connect GitHub repository

### Your Own Server (VPS/Shared Hosting)
1. Build the app: `npm run build`
2. Upload the `dist` folder to your server
3. Point your domain to the `dist` folder
4. Configure server for client-side routing (all routes → index.html)

---

## 📝 Pre-Deployment Checklist

- [ ] Get a Google Maps API Key from [Google Cloud Console](https://console.cloud.google.com/)
- [ ] Enable Maps JavaScript API and Places API
- [ ] Add billing to Google Cloud (required for Maps)
- [ ] Set up environment variables for the API key
- [ ] Test the app locally before deploying
- [ ] Choose a custom domain (optional)

---

## 🔑 Google Maps API Key Setup

1. Go to [Google Cloud Console](https://console.cloud.google.com/)
2. Create a new project or select existing
3. Enable these APIs:
   - Maps JavaScript API
   - Places API
   - Geocoding API
4. Go to Credentials → Create Credentials → API Key
5. Restrict your API key:
   - Application restrictions: HTTP referrers
   - Add your website URL: `https://yourdomain.com/*`
   - API restrictions: Select the 3 APIs above
6. Copy the API key and add it to your hosting platform

---

## 🎯 Your App Features (All Working!)

✅ Welcome/Onboarding screen with car parking image  
✅ Login & Registration  
✅ Google Maps integration with UAEU campus  
✅ Color-coded parking areas (Students, Faculty, Staff-only)  
✅ Gender-specific parking zones  
✅ Real-time parking availability  
✅ Reserve parking with date/time selection  
✅ Reservation confirmation with email  
✅ Active parking sessions management  
✅ End/Cancel session functionality  
✅ Notifications & reminders  
✅ Digital access permit with QR code  
✅ Payment methods page  
✅ User profile management  
✅ Settings page  
✅ Bottom navigation bar  
✅ Dark theme (#1a1d29 background)  
✅ Burgundy/Orange accents (#7a3a4a, #d97538)  
✅ Pricing: AED 1.50/hour + AED 0.50 service fee  
✅ Fully responsive design  

---

## 🆘 Need Help?

**Common Issues:**

**Build fails:** Make sure all dependencies are installed (`npm install`)

**Maps don't show:** Add Google Maps API key to environment variables

**Routes don't work:** Make sure redirects are configured (netlify.toml or vercel.json)

**App is slow:** Enable compression and caching on your hosting platform

---

## 📊 Recommended: Netlify

**Why Netlify?**
- ✅ Easiest deployment (drag & drop)
- ✅ Free tier (100GB bandwidth/month)
- ✅ Automatic HTTPS
- ✅ Custom domains
- ✅ Instant rollbacks
- ✅ Form handling
- ✅ Environment variables built-in

**Your app will be live in under 2 minutes!** 🚀

---

*Last updated: January 30, 2026*
