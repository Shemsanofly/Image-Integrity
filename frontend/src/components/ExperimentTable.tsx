import { Link } from "react-router-dom";
import { formatDateTime, shortHash } from "../lib/format";
import type { Experiment } from "../types/api";
import { StatusBadge } from "./badges";

export function ExperimentTable({ items, showImage = false }: { items: Experiment[]; showImage?: boolean }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-left text-sm">
        <thead className="border-b border-stone-200 text-xs uppercase tracking-wide text-stone-600">
          <tr>
            <th className="py-2 pr-4 font-medium">When</th>
            <th className="py-2 pr-4 font-medium">Attack</th>
            {showImage && <th className="py-2 pr-4 font-medium">Original</th>}
            <th className="py-2 pr-4 font-medium">Status</th>
            <th className="py-2 pr-4 font-medium">Modified SHA-256</th>
            <th className="py-2 font-medium">Hash changed</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-stone-100">
          {items.map((e) => (
            <tr key={e.id} className="hover:bg-stone-50">
              <td className="whitespace-nowrap py-2 pr-4 text-stone-700">
                <Link to={`/attacker/experiments/${e.id}`} className="text-accent-text hover:underline">
                  {formatDateTime(e.created_at)}
                </Link>
              </td>
              <td className="py-2 pr-4">
                <span className="text-stone-600">{e.attack_type} / </span>
                {e.operation}
              </td>
              {showImage && (
                <td className="py-2 pr-4">
                  <Link to={`/attacker/lab?image=${e.original_image_id}`} className="font-mono text-xs text-accent-text hover:underline">
                    {shortHash(e.original_image_id, 8)}
                  </Link>
                </td>
              )}
              <td className="py-2 pr-4"><StatusBadge value={e.execution_status} /></td>
              <td className="py-2 pr-4 font-mono text-xs">{e.modified_sha256 ? shortHash(e.modified_sha256, 16) : "—"}</td>
              <td className="py-2">{e.hash_changed === null ? "—" : e.hash_changed ? "yes" : "no"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
