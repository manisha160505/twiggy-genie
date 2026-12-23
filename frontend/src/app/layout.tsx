import type { Metadata } from "next";
import { Baloo_2, Mukta } from "next/font/google";
import type { ReactNode } from "react";
import { UserProvider } from "@/features/auth/UserProvider";
import "./globals.css";

const mukta = Mukta({ subsets: ["latin", "devanagari"], weight: ["400", "500", "600", "700"], variable: "--font-mukta" });
const baloo = Baloo_2({ subsets: ["latin", "devanagari"], weight: ["600", "700"], variable: "--font-baloo" });

export const metadata: Metadata = {
  title: "Twiggy Genie",
  description: "Tell Genie what you feel like eating. It finds it, checks it's safe for you, and orders when you say yes.",
  icons: "/icon.svg",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en" className={`${mukta.variable} ${baloo.variable}`}>
      <body>
        <UserProvider>{children}</UserProvider>
      </body>
    </html>
  );
}
