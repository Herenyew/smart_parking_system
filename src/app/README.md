# 🚗 Sharjah Smart Parking App

> **Historical Figma export documentation.** Feature and deployment claims below describe the original visual prototype, not the implemented services. See the [current full-stack README](../../README.md) for setup, supported features, and limitations. Payments, live sensor data, Google sign-in, and QR permits are not connected.

A comprehensive smart parking management system for Sharjah public parking with real-time parking availability, reservations, session management, and digital parking permits.

![Theme: Dark (#1a1d29) with Burgundy (#7a3a4a) and Orange (#d97538) accents]

---

## ✨ Features

### 🎯 Core Functionality
- **Real-time Parking Map** - Interactive Google Maps showing Sharjah parking zones
- **Color-coded Zones** - Paid zones, Free zones, Street parking, Parking lots
- **Smart Reservations** - Reserve parking spots with date/time selection
- **Session Management** - Track active sessions, extend time, or end sessions
- **Digital Parking Permit** - QR code for monthly passes and special permits
- **Notifications** - Reminders for expiring sessions and confirmations
- **Payment Integration** - Manage payment methods (AED 3.00/hour + AED 1.00 service fee)

### 📱 Pages
1. **Welcome/Onboarding** - Introduction with car parking imagery
2. **Login & Registration** - User authentication
3. **Parking Map** - Live parking availability across Sharjah
4. **Reserve Parking** - Date, time, and spot selection
5. **Confirmation** - Booking confirmation with email notification
6. **Parking Sessions** - Active, upcoming, and past sessions
7. **Notifications** - Alerts and reminders
8. **Parking Permit** - Digital permit with QR code for monthly passes
9. **Payment Methods** - Card and wallet management
10. **Profile** - User information and vehicle details
11. **Settings** - App preferences

### 🎨 Design
- Dark theme with #1a1d29 background
- Burgundy (#7a3a4a) and Orange (#d97538) accent colors
- Bold, large typography for accessibility
- Responsive design for mobile and desktop
- Consistent bottom navigation bar

---

## 🚀 Quick Start

### Prerequisites
- Node.js 16+ and npm
- Google Maps API key

### Installation
```bash
# Install dependencies
npm install

# Run development server
npm run dev

# Build for production
npm run build
```

### Environment Variables
Create a `.env` file:
```
VITE_GOOGLE_MAPS_API_KEY=your_google_maps_api_key_here
```

---

## 📦 Deployment

**See [DEPLOYMENT.md](./DEPLOYMENT.md) for detailed deployment instructions.**

### Quick Deploy to Netlify (Recommended)
1. Drag and drop your project to [Netlify Drop](https://app.netlify.com/drop)
2. Add Google Maps API key in environment variables
3. Done! Your app is live 🎉

---

## 🏗️ Tech Stack

- **React 18** with TypeScript
- **React Router** for navigation
- **Tailwind CSS** for styling
- **Google Maps API** for interactive maps
- **Lucide React** for icons
- **Shadcn/UI** components

---

## 🗺️ Parking Areas

### Sharjah Public Parking Zones
1. **Al Majaz Waterfront** - Paid parking lot (200 spots)
2. **Al Qasba Area** - Paid street parking (150 spots)
3. **Rolla Square** - Paid parking lot (120 spots)
4. **Sharjah City Centre** - Free parking lot (450 spots)
5. **Al Nahda Park Area** - Paid street parking (80 spots)
6. **Sharjah Corniche** - Paid parking lot (180 spots)
7. **King Faisal Street** - Paid street parking (60 spots)
8. **Mega Mall Parking** - Free parking lot (500 spots)

### Pricing
- **Hourly Rate:** AED 3.00/hour (paid zones)
- **Service Fee:** AED 1.00 per booking
- **Free Zones:** No charge at designated free parking areas

---

## 📱 Navigation

Bottom navigation bar provides quick access to:
- 🗺️ Map
- 📝 Sessions
- 🔔 Notifications
- 👤 Profile

---

## 🔐 Authentication

- Email/password registration and login
- Google sign-in option
- Protected routes (redirects to login if not authenticated)
- User profile management
- Onboarding flow for new users

---

## 🎫 Parking Permit

Digital permits include:
- QR code for quick verification
- User details and permit ID
- Vehicle registration information
- Valid dates and zones
- Permit type (Monthly, Disabled Access, etc.)

---

## 📊 Session Management

- View active parking sessions
- Extend parking time
- Track duration and fees
- End session early
- Cancel upcoming reservations
- View session history

---

## 🔔 Notifications

- Booking confirmations
- Session expiration warnings (30 min, 15 min)
- Payment receipts
- Reservation reminders
- Mark all as read / Clear all

---

## 🛠️ Development

### Project Structure
```
/
├── App.tsx                 # Main app with routing
├── components/
│   ├── WelcomePage.tsx
│   ├── LoginPage.tsx
│   ├── RegisterPage.tsx
│   ├── ParkingMapPage.tsx
│   ├── ReserveParkingPage.tsx
│   ├── ReservationConfirmationPage.tsx
│   ├── ParkingSessionsPage.tsx
│   ├── NotificationsPage.tsx
│   ├── AccessPermitPage.tsx
│   ├── PaymentMethodsPage.tsx
│   ├── ProfilePage.tsx
│   ├── SettingsPage.tsx
│   ├── BottomNavigation.tsx
│   └── ui/                # Reusable UI components
├── styles/
│   └── globals.css        # Global styles and theme
├── netlify.toml           # Netlify config
├── vercel.json            # Vercel config
└── DEPLOYMENT.md          # Deployment guide
```

### Adding Features
All pages are modular React components. To add features:
1. Create component in `/components`
2. Add route in `App.tsx`
3. Import and use in relevant pages

---

## 🌐 Browser Support

- Chrome/Edge (latest)
- Firefox (latest)
- Safari (latest)
- Mobile browsers (iOS Safari, Chrome Mobile)

---

## 📄 License

This project is for Sharjah public parking management. All rights reserved.

---

## 👥 Support

For issues or questions about deployment, see [DEPLOYMENT.md](./DEPLOYMENT.md)

---

**Built with ❤️ for Sharjah**

*Smart Parking Made Simple*
