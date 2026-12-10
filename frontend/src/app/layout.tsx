import type { Metadata } from "next";
import Link from "next/link";
import "./globals.css";
import "./game-theme.css";

export const metadata: Metadata = {
  title: "학습 노트",
  description: "알려주는 AI가 아니라, 알게 만드는 AI",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="ko">
      <body>
        <header className="topbar">
          <div className="wrap topbar-in">
            <Link href="/" className="brand">학습 노트</Link>
            <span className="muted small">내 계정</span>
          </div>
        </header>
        {children}
      </body>
    </html>
  );
}
