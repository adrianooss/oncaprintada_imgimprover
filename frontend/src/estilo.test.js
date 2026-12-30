import { readFileSync } from 'node:fs'
import process from 'node:process'
import { describe, expect, it } from 'vitest'

// O jsdom não calcula layout, então aqui só dá para conferir a regra escrita.
// A medida de verdade, a 320 px, é a bateria visual (bateria.md).
// Lido do disco: o Vitest entrega CSS vazio, até com ?raw.
const css = readFileSync(`${process.cwd()}/src/App.css`, 'utf-8')

describe('App.css', () => {
  it('a barra de ações quebra linha em tela estreita', () => {
    // Cicatriz: o botão Copiar entrou e a barra passou a medir 486 px em 320.
    const regra = css.match(/^\.control-actions \{([^}]*)\}/m)?.[1]
    expect(regra).toMatch(/flex-wrap:\s*wrap/)
  })
})
