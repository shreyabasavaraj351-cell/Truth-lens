export default function CheckTabs({ t, tab, onSelectTab }) {
  const tabs = [
    { id: "text", label: t.tabText },
    { id: "image", label: t.tabImage },
    { id: "video", label: t.tabVideo },
    { id: "link", label: t.tabLink },
  ];

  function handleKeyDown(e, idx) {
    if (e.key === "ArrowRight") {
      e.preventDefault();
      onSelectTab(tabs[(idx + 1) % tabs.length].id);
    } else if (e.key === "ArrowLeft") {
      e.preventDefault();
      onSelectTab(tabs[(idx - 1 + tabs.length) % tabs.length].id);
    }
  }

  return (
    <div className="tabs tabs-4" role="tablist" aria-label="Check mode">
      {tabs.map((item, idx) => (
        <button
          key={item.id}
          type="button"
          role="tab"
          id={`tab-${item.id}`}
          aria-selected={tab === item.id}
          aria-controls={`panel-${item.id}`}
          tabIndex={tab === item.id ? 0 : -1}
          className={`tab ${tab === item.id ? "active" : ""}`}
          onClick={() => onSelectTab(item.id)}
          onKeyDown={(e) => handleKeyDown(e, idx)}
        >
          {item.label}
        </button>
      ))}
    </div>
  );
}
