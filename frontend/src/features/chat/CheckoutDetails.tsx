"use client";

import { useEffect, useState, type FormEvent } from "react";
import { useSession } from "@/features/auth/UserProvider";
import { api, messageOf } from "@/lib/api";
import { PAYMENTS, type Checkout, type Payment, type Preview } from "@/lib/types";

/** Where the order goes and how it is paid. Saving asks the server for a new bill, so a yes always matches what is shown. */
export function CheckoutDetails({ preview, onSave }: { preview: Preview; onSave?: (change: Checkout) => Promise<void> }) {
  const { user } = useSession();
  const profile = user?.profile;
  const [chosen, setChosen] = useState<Payment | null>(null); // Picked in the form, not saved yet
  const payment = chosen ?? preview.payment_method ?? profile?.payment ?? PAYMENTS[0]; // Older bills were saved without one
  const needsStreet = !!onSave && !profile?.address_line;
  const [editing, setEditing] = useState(false);
  const [areas, setAreas] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const open = !!onSave && (editing || needsStreet);

  useEffect(() => {
    if (!open || !profile) return;
    api<{ areas: Record<string, string[]> }>("/profile/options").then((o) => setAreas(o.areas[profile.city] ?? []), () => {});
  }, [open, profile]);

  async function save(change: Checkout) {
    if (!onSave) return;
    setBusy(true);
    setError("");
    try {
      await onSave(change);
      setEditing(false);
      setChosen(null);
    } catch (e) {
      setError(messageOf(e));
    } finally {
      setBusy(false);
    }
  }
  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    save({ address_line: String(form.get("address_line")).trim(), area: String(form.get("area")), payment });
  }

  if (!onSave || !profile)
    return (
      <p className="mt-3 text-soft">
        Delivering to {preview.delivery_address}. {payment}.
      </p>
    );
  const payAt = (onPick: (p: Payment) => void) => (
    <fieldset disabled={busy}>
      <legend className="mb-1.5 font-semibold">Pay at the door</legend>
      <div className="flex flex-wrap gap-2">
        {PAYMENTS.map((p) => (
          <label key={p} className="chip">
            <input type="radio" name="payment" className="sr-only" checked={payment === p} onChange={() => onPick(p)} />
            {p.split(" ")[0]}
          </label>
        ))}
      </div>
    </fieldset>
  );
  return (
    <div className="mt-3 space-y-3 border-t border-dashed border-line pt-3">
      {open ? (
        <form onSubmit={submit} className="space-y-3">
          <label className="block font-semibold">
            Flat and street
            <input id="flat-and-street" className="field mt-1 font-normal" name="address_line" autoComplete="street-address" required maxLength={160} defaultValue={profile.address_line} />
          </label>
          <label className="block font-semibold">
            Area in {profile.city}
            <select key={areas.length} className="field mt-1 font-normal" name="area" defaultValue={profile.area}>
              {(areas.length ? areas : [profile.area]).map((a) => (
                <option key={a}>{a}</option>
              ))}
            </select>
          </label>
          {payAt(setChosen)}
          <div className="flex flex-wrap gap-2">
            <button className="btn-main" disabled={busy}>
              Save and continue
            </button>
            {!needsStreet && (
              <button type="button" className="btn-quiet" disabled={busy} onClick={() => (setEditing(false), setChosen(null))}>
                Keep as it was
              </button>
            )}
          </div>
        </form>
      ) : (
        <div className="flex items-start justify-between gap-3">
          <p className="min-w-0">
            <span className="block font-semibold">Deliver to</span>
            <span className="break-words">{preview.delivery_address}</span>
          </p>
          <button className="btn-quiet shrink-0" disabled={busy} onClick={() => setEditing(true)}>
            Change<span className="sr-only"> address</span>
          </button>
        </div>
      )}
      {!open && payAt((p) => save({ address_line: profile.address_line, area: profile.area, payment: p }))}
      {error && (
        <p role="alert" className="text-chilli">
          {error}
        </p>
      )}
    </div>
  );
}
