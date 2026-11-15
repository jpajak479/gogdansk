/** Ogranicza liczbę jednocześnie wykonywanych zadań asynchronicznych (reszta czeka w kolejce). */
export function createLimiter(max: number) {
  let running = 0
  const queue: (() => void)[] = []

  const next = () => {
    running -= 1
    queue.shift()?.()
  }

  return async function limit<T>(task: () => Promise<T>): Promise<T> {
    if (running >= max) await new Promise<void>((resolve) => queue.push(resolve))
    running += 1
    try {
      return await task()
    } finally {
      next()
    }
  }
}
