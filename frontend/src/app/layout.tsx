import type { Metadata } from "next";
import Link from "next/link";
import Image from "next/image";
import "./globals.css";
import "./game-theme.css";

export const metadata: Metadata = {
  title: "Learnway",
  description: "알려주는 AI가 아니라, 알게 만드는 AI",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="ko">
      <body>
        <header className="topbar">
          <div className="wrap topbar-in">
            <Link href="/" className="brand">
              <Image
                src="/learnway.png"
                alt="Learnway"
                width={140}
                height={24}
                style={{ width: 140, height: "auto", display: "block" }}
                priority
              />
            </Link>
            <span className="muted small">내 계정</span>
          </div>
        </header>
        {children}
      </body>
    </html>
  );
}