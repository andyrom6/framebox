import { Avatar, AvatarFallback, AvatarImage } from "@/components/ui/avatar"
import { Card, CardContent, CardFooter } from "@/components/ui/card"

export function TestimonialCard({
  quote,
  name,
  role,
  avatarUrl,
  rating,
}: {
  quote: string
  name: string
  role?: string
  avatarUrl?: string
  /** 1 to 5. Leave out to hide the stars. */
  rating?: number
}) {
  const initials = name
    .split(" ")
    .map((part) => part[0])
    .join("")
    .slice(0, 2)
    .toUpperCase()

  return (
    <Card className="h-full">
      <CardContent className="space-y-3 pt-6">
        {rating ? (
          <p aria-label={`${rating} out of 5 stars`} className="text-amber-500">
            {"★".repeat(rating)}
            <span className="text-muted-foreground/40">{"★".repeat(5 - rating)}</span>
          </p>
        ) : null}
        <blockquote className="text-pretty leading-relaxed">“{quote}”</blockquote>
      </CardContent>
      <CardFooter className="gap-3">
        <Avatar>
          {avatarUrl ? <AvatarImage src={avatarUrl} alt="" /> : null}
          <AvatarFallback>{initials}</AvatarFallback>
        </Avatar>
        <div className="text-sm">
          <p className="font-medium">{name}</p>
          {role ? <p className="text-muted-foreground">{role}</p> : null}
        </div>
      </CardFooter>
    </Card>
  )
}
