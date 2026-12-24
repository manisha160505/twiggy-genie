import { Shell } from "@/components/Shell";
import { RestaurantMenu } from "@/features/browse/RestaurantMenu";

export default async function Page({ params }: { params: Promise<{ id: string }> }) {
  return (
    <Shell>
      <RestaurantMenu id={(await params).id} />
    </Shell>
  );
}
