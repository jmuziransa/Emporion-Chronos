import { redirect } from "next/navigation";

/**
 * The platform's front door is the trade screen (the references' /trade
 * is the first page); everything else hangs off its rail. The old
 * terminal lives at /trade now — this route just points there.
 */
export default function Home() {
  redirect("/trade");
}
