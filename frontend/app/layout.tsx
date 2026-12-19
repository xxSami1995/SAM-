import "./globals.css";
import { AppProvider } from "@/lib/app";

export const metadata = { title: "SAM ERP | زيوت سما", description: "SAMA Oil integrated ERP" };
export const viewport = { width: "device-width", initialScale: 1, themeColor: "#11983C" };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="ar" dir="rtl">
      <head>
        <link rel="icon" href="/logo.png" />
        <link rel="preconnect" href="https://fonts.googleapis.com" />
        <link href="https://fonts.googleapis.com/css2?family=IBM+Plex+Sans+Arabic:wght@400;500;600;700&display=swap" rel="stylesheet" />
      </head>
      <body>
        <AppProvider>{children}</AppProvider>
      </body>
    </html>
  );
}
