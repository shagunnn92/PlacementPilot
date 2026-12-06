import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "PlacementPilot | Evidence-based job matching",
  description: "Compare job requirements with skills supported by your resume and project evidence.",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
