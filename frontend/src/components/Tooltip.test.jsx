import { fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { Tooltip } from './Tooltip.jsx'

// O jsdom não calcula layout: aqui a posição do controle e a altura da dica são
// ditadas. A medida de verdade é o V7 da bateria visual.
function abrir(topoDoControle) {
  vi.spyOn(HTMLElement.prototype, 'offsetHeight', 'get').mockReturnValue(80)
  render(<Tooltip id="dica" text="Explicação"><button>Conferir</button></Tooltip>)
  const caixa = screen.getByRole('button').parentElement
  caixa.getBoundingClientRect = () => ({ top: topoDoControle })
  fireEvent.pointerEnter(caixa)
  return screen.getByRole('tooltip')
}

describe('Tooltip', () => {
  afterEach(() => vi.restoreAllMocks())

  it('regressão: com a página rolada, a dica abre para baixo em vez de sair cortada', () => {
    expect(abrir(40)).toHaveClass('abaixo')
  })

  it('com espaço em cima, continua em cima e não cobre o resultado', () => {
    expect(abrir(200)).not.toHaveClass('abaixo')
  })

  it('o teclado também abre a dica no lugar certo', () => {
    const dica = abrir(200)
    dica.parentElement.getBoundingClientRect = () => ({ top: 40 })
    fireEvent.focus(screen.getByRole('button'))
    expect(dica).toHaveClass('abaixo')
  })
})
