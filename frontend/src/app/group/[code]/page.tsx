import { GroupRoom } from "@/features/groups/GroupRoom";

export default async function Page({ params }: { params: Promise<{ code: string }> }) {
  return <GroupRoom code={(await params).code} />;
}
