// No paths are built ahead of time: each one renders on its first visit and is then served from cache,
// refreshed on the inherited `revalidate`. Without this the segment would render on every request.
export async function generateStaticParams() {
  return [];
}

export default function Layout({ children }: { children: React.ReactNode }) {
  return children;
}
