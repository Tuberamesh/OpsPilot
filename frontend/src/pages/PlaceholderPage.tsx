interface PlaceholderPageProps {
  title: string
}

export function PlaceholderPage({ title }: PlaceholderPageProps) {
  return (
    <div className="page-stack">
      <div className="page-heading">
        <div>
          <div className="eyebrow">WORKSPACE</div>
          <h1>{title}</h1>
          <p className="page-description">
            This section will be implemented in a later development phase.
          </p>
        </div>
      </div>
    </div>
  )
}
