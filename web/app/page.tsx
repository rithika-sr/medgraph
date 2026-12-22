import { redirect } from "next/navigation";

// Temporary: the landing page replaces this in the next change.
export default function Home() {
  redirect("/explore");
}
