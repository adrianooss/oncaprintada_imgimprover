export function Tooltip({ id, text, children }) {
  return (
    <div className="tooltip-wrapper">
      {children}
      <span id={id} className="tooltip-text" role="tooltip">
        {text}
      </span>
    </div>
  );
}
