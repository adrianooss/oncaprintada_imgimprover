import { useRef, useState } from "react";

const FOLGA = 8; // o mesmo respiro do CSS

export function Tooltip({ id, text, children }) {
  const dica = useRef(null);
  const [abaixo, setAbaixo] = useState(false);

  // Em cima, para não cobrir o resultado. Só desce quando a página rolou e a
  // dica sairia pelo topo da tela.
  function posicionar(e) {
    const ancora = dica.current.offsetParent ?? e.currentTarget;
    setAbaixo(ancora.getBoundingClientRect().top < dica.current.offsetHeight + FOLGA);
  }

  return (
    <div className="tooltip-wrapper" onPointerEnter={posicionar} onFocus={posicionar}>
      {children}
      <span ref={dica} id={id} className={`tooltip-text${abaixo ? " abaixo" : ""}`} role="tooltip">
        {text}
      </span>
    </div>
  );
}
