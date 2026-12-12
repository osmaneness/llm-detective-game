import { useState } from "react";
import Game from "./Game";
import Menu from "./Menu";

// Hangi ekranın görüneceğine karar verir: hikâye seçilmediyse ana menü, seçildiyse oyun.
export default function App() {
  const [storyId, setStoryId] = useState<string | null>(null);

  if (!storyId) return <Menu onPlay={setStoryId} />;
  // key: başka bir hikâyeye geçilince oyun ekranı sıfırdan kurulsun, eski durum taşınmasın.
  return <Game key={storyId} storyId={storyId} onMenu={() => setStoryId(null)} />;
}
