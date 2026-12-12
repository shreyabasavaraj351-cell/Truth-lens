import { useEffect, useRef, useState } from "react";

const SPEECH_LOCALES = {
  en: "en-IN",
  hi: "hi-IN",
  kn: "kn-IN",
};

function hasSpeechSynthesis() {
  return (
    typeof window !== "undefined" &&
    "speechSynthesis" in window &&
    "SpeechSynthesisUtterance" in window
  );
}

export default function VoiceOutput({ result, uiLang, t }) {
  const [speaking, setSpeaking] = useState(false);
  const [message, setMessage] = useState("");
  const utteranceRef = useRef(null);
  const locale = SPEECH_LOCALES[uiLang] || SPEECH_LOCALES.en;

  useEffect(() => {
    if (hasSpeechSynthesis()) window.speechSynthesis.cancel();
    utteranceRef.current = null;
    setSpeaking(false);
    setMessage("");
  }, [result, locale]);

  useEffect(
    () => () => {
      if (hasSpeechSynthesis()) window.speechSynthesis.cancel();
    },
    [],
  );

  function readAloud() {
    if (!hasSpeechSynthesis()) {
      setMessage(t.voiceOutputUnsupported);
      return;
    }

    const verdict =
      result.verdict === "Real"
        ? t.verdictReal
        : result.verdict === "Fake"
        ? t.verdictFake
        : t.verdictUncertain;
    const reasons = Array.isArray(result.reasons) ? result.reasons.slice(0, 3) : [];
    const speechText = [
      `${t.voiceVerdict}: ${verdict}.`,
      `${t.voiceConfidence}: ${result.confidence} ${t.voicePercent}.`,
      `${t.voiceReasons}: ${reasons.length ? reasons.join(". ") : t.voiceNoReasons}.`,
    ].join(" ");

    window.speechSynthesis.cancel();
    const utterance = new window.SpeechSynthesisUtterance(speechText);
    utterance.lang = locale;
    const voices = window.speechSynthesis.getVoices();
    const languageCode = locale.toLowerCase().split("-")[0];
    const matchingVoice = voices.find(
      (voice) => (voice.lang || "").toLowerCase().split("-")[0] === languageCode,
    );
    if (matchingVoice) {
      utterance.voice = matchingVoice;
    } else {
      const defaultVoice = voices.find((voice) => voice.default);
      if (defaultVoice) utterance.voice = defaultVoice;
      setMessage(t.voiceNoVoice);
    }

    utterance.onstart = () => setSpeaking(true);
    utterance.onend = () => {
      setSpeaking(false);
      utteranceRef.current = null;
    };
    utterance.onerror = (event) => {
      setSpeaking(false);
      utteranceRef.current = null;
      if (event.error !== "interrupted" && event.error !== "canceled") {
        setMessage(t.voiceOutputError);
      }
    };

    try {
      utteranceRef.current = utterance;
      window.speechSynthesis.speak(utterance);
      setSpeaking(true);
    } catch {
      utteranceRef.current = null;
      setSpeaking(false);
      setMessage(t.voiceOutputError);
    }
  }

  function stopReading() {
    if (hasSpeechSynthesis()) window.speechSynthesis.cancel();
    utteranceRef.current = null;
    setSpeaking(false);
  }

  return (
    <div className="voice-output-controls">
      <button type="button" className="ghost" onClick={readAloud}>
        {t.voiceReadAloud}
      </button>
      {speaking && (
        <button type="button" className="ghost" onClick={stopReading}>
          {t.voiceStopReading}
        </button>
      )}
      {message && <span className="voice-note" role="status">{message}</span>}
    </div>
  );
}
