import { useEffect, useRef, useState } from "react";

const SPEECH_LOCALES = {
  en: "en-IN",
  hi: "hi-IN",
  kn: "kn-IN",
};

function getRecognitionConstructor() {
  if (typeof window === "undefined") return null;
  return window.SpeechRecognition || window.webkitSpeechRecognition || null;
}

export default function VoiceInput({ uiLang, t, onTranscript }) {
  const [listening, setListening] = useState(false);
  const [message, setMessage] = useState("");
  const recognitionRef = useRef(null);
  const transcriptHandlerRef = useRef(onTranscript);
  transcriptHandlerRef.current = onTranscript;

  const Recognition = getRecognitionConstructor();
  const locale = SPEECH_LOCALES[uiLang] || SPEECH_LOCALES.en;

  useEffect(() => {
    if (recognitionRef.current) {
      recognitionRef.current.stop();
      recognitionRef.current = null;
      setListening(false);
    }
    setMessage("");
  }, [locale]);

  useEffect(
    () => () => {
      recognitionRef.current?.abort();
    },
    [],
  );

  function toggleListening() {
    if (listening) {
      recognitionRef.current?.stop();
      setListening(false);
      return;
    }

    if (!Recognition) return;

    setMessage("");
    const recognition = new Recognition();
    recognition.lang = locale;
    recognition.continuous = true;
    recognition.interimResults = false;
    recognition.onresult = (event) => {
      const transcript = Array.from(event.results)
        .slice(event.resultIndex)
        .map((result) => result[0]?.transcript || "")
        .join(" ")
        .trim();
      if (transcript) transcriptHandlerRef.current(transcript);
    };
    recognition.onerror = (event) => {
      if (event.error === "not-allowed" || event.error === "service-not-allowed") {
        setMessage(t.voicePermissionDenied);
      } else if (event.error === "no-speech") {
        setMessage(t.voiceNoSpeech);
      } else if (event.error !== "aborted") {
        setMessage(t.voiceInputError);
      }
      setListening(false);
      recognitionRef.current = null;
    };
    recognition.onend = () => {
      setListening(false);
      if (recognitionRef.current === recognition) recognitionRef.current = null;
    };

    try {
      recognition.start();
      recognitionRef.current = recognition;
      setListening(true);
    } catch {
      setListening(false);
      setMessage(t.voiceInputError);
    }
  }

  if (!Recognition) {
    return <p className="voice-note" role="status">{t.voiceUnsupported}</p>;
  }

  return (
    <div className="voice-controls">
      <button
        type="button"
        className="ghost voice-button"
        onClick={toggleListening}
        aria-label={listening ? t.voiceStopListening : t.voiceInput}
        aria-pressed={listening}
      >
        {listening ? t.voiceStopListening : t.voiceInput}
      </button>
      {listening && <span className="voice-note" role="status">{t.voiceListening}</span>}
      {message && <span className="voice-note" role="alert">{message}</span>}
    </div>
  );
}
