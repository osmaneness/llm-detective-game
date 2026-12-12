// Suçlama penceresi ve oyun sonu ekranı.

import { FormEvent, useState } from "react";
import { Suspect, Verdict } from "./api";

const MAX_REASONING = 1500; // backend'deki AccuseRequest ile aynı

interface AccuseDialogProps {
  hint: string; // hikâyeye özel yer tutucu metin
  suspects: Suspect[];
  // Suçlamayı gönderir; hata olursa fırlatır, pencere hatayı gösterir.
  onSubmit: (suspectId: string, reasoning: string) => Promise<void>;
  onCancel: () => void;
}

export function AccuseDialog({ suspects, hint, onSubmit, onCancel }: AccuseDialogProps) {
  const [suspectId, setSuspectId] = useState("");
  const [reasoning, setReasoning] = useState("");
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    if (!suspectId || !reasoning.trim() || sending) return;
    setSending(true);
    setError(null);
    try {
      await onSubmit(suspectId, reasoning.trim());
      // Başarılıysa üst bileşen bu pencereyi kapatıp sonuç ekranını açar.
    } catch (err) {
      setError(err instanceof Error ? err.message : "Bir hata oluştu.");
      setSending(false);
    }
  }

  return (
    <div className="overlay">
      <form className="sheet" role="dialog" aria-label="Suçlama" onSubmit={handleSubmit}>
        <h2>Suçlama</h2>
        <p className="warning">Tek hakkınız var. Suçlamadan sonra dosya kapanır.</p>

        <fieldset>
          <legend>Katil kim?</legend>
          {suspects.map((s) => (
            <label key={s.id} className="choice">
              <input
                type="radio"
                name="suspect"
                value={s.id}
                checked={suspectId === s.id}
                onChange={() => setSuspectId(s.id)}
              />
              {s.name} <span>({s.role})</span>
            </label>
          ))}
        </fieldset>

        <label className="field">
          Gerekçeniz: cinayeti nasıl işledi ve neden?
          <textarea
            value={reasoning}
            onChange={(event) => setReasoning(event.target.value)}
            maxLength={MAX_REASONING}
            rows={6}
            placeholder={hint}
          />
        </label>

        {error && <p className="error">{error}</p>}

        <div className="sheet-actions">
          <button type="button" className="quiet" onClick={onCancel} disabled={sending}>
            Vazgeç
          </button>
          <button type="submit" disabled={!suspectId || !reasoning.trim() || sending}>
            {sending ? "Değerlendiriliyor…" : "Suçla"}
          </button>
        </div>
      </form>
    </div>
  );
}

interface VerdictScreenProps {
  verdict: Verdict;
  onClose: () => void; // konuşmaları yeniden okumak için
  onNewGame: () => void;
}

export function VerdictScreen({ verdict, onClose, onNewGame }: VerdictScreenProps) {
  const won = verdict.outcome === "tam" || verdict.outcome === "kazandin";
  const checks = [
    { label: "Katil", ok: verdict.killer_ok },
    { label: "Yöntem", ok: verdict.method_ok },
    { label: "Sebep", ok: verdict.motive_ok },
  ];

  return (
    <div className="overlay">
      <div className="sheet" role="dialog" aria-label="Sonuç">
        <h2 className={won ? "won" : "lost"}>{verdict.title}</h2>
        <p>
          Suçladığınız kişi: <strong>{verdict.accused_name}</strong>
        </p>
        <p>{verdict.summary}</p>

        <ul className="checks">
          {checks.map((check) => (
            <li key={check.label} className={check.ok ? "ok" : "miss"}>
              {check.ok ? "✓" : "✗"} {check.label}
            </li>
          ))}
        </ul>

        <p className="stats">
          {verdict.questions_asked} soru sordunuz · {verdict.critical_total} kilit ipucundan{" "}
          {verdict.critical_found} tanesini buldunuz
        </p>

        <h3>Gerçekte ne oldu</h3>
        <p className="epilogue">{verdict.epilogue}</p>

        <div className="sheet-actions">
          <button type="button" className="quiet" onClick={onClose}>
            Konuşmalara bak
          </button>
          <button type="button" onClick={onNewGame}>
            Yeni oyun
          </button>
        </div>
      </div>
    </div>
  );
}
