"use client"

import { useState } from "react"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"

type Status = "idle" | "sending" | "done" | "error"

export function EmailCapture({
  title = "Join the waitlist",
  description = "Be first to know when we launch.",
  buttonLabel = "Notify me",
  endpoint,
}: {
  title?: string
  description?: string
  buttonLabel?: string
  /** URL that accepts a JSON POST of { email }. */
  endpoint: string
}) {
  const [email, setEmail] = useState("")
  const [status, setStatus] = useState<Status>("idle")

  async function onSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault()
    setStatus("sending")
    try {
      const res = await fetch(endpoint, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email }),
      })
      setStatus(res.ok ? "done" : "error")
    } catch {
      setStatus("error")
    }
  }

  return (
    <section className="mx-auto w-full max-w-md space-y-4 text-center">
      <h2 className="text-2xl font-semibold tracking-tight">{title}</h2>
      <p className="text-muted-foreground">{description}</p>
      {status === "done" ? (
        <p role="status" className="font-medium">
          Thanks, you're on the list.
        </p>
      ) : (
        <form onSubmit={onSubmit} className="flex gap-2">
          <label htmlFor="email-capture" className="sr-only">
            Email address
          </label>
          <Input
            id="email-capture"
            type="email"
            required
            autoComplete="email"
            placeholder="you@example.com"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
          />
          <Button type="submit" disabled={status === "sending"}>
            {status === "sending" ? "Sending…" : buttonLabel}
          </Button>
        </form>
      )}
      {status === "error" && (
        <p role="alert" className="text-sm text-destructive">
          Something went wrong. Please try again.
        </p>
      )}
    </section>
  )
}
