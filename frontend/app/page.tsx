import { NewDebate } from "@/components/NewDebate";
import { ShowcaseHome } from "@/components/ShowcaseHome";
import { SHOWCASE } from "@/lib/api";

export default function Home() {
  return SHOWCASE ? <ShowcaseHome /> : <NewDebate />;
}
