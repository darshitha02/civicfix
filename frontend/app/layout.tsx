import type { Metadata } from "next";
import "./globals.css";
export const metadata:Metadata={title:"CivicFix | Better neighborhoods start here",description:"Report public issues and track community progress."};
export default function RootLayout({children}:{children:React.ReactNode}){return <html lang="en"><body>{children}</body></html>}
