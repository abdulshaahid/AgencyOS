"use client";

import React, { useState, useMemo } from "react";
import Link from "next/link";
import {
  Building2,
  Search,
  Plus,
  Share2,
  SlidersHorizontal,
  Calendar,
  Layers,
  ChevronDown,
  DollarSign,
  Users,
} from "lucide-react";
import { createClientAction } from "@/lib/clients/actions";
import { formatDate } from "@/lib/utils";

interface ClientListProps {
  clients: any[];
  managers: any[];
  canCreate: boolean;
}

export function ClientList({ clients: initialClients, managers, canCreate }: ClientListProps) {
  const [clients, setClients] = useState(initialClients);
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("ALL");
  const [showAddModal, setShowAddModal] = useState(false);

  // Form states
  const [name, setName] = useState("");
  const [companyName, setCompanyName] = useState("");
  const [contactPerson, setContactPerson] = useState("");
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [website, setWebsite] = useState("");
  const [address, setAddress] = useState("");
  const [accountManagerId, setAccountManagerId] = useState("");
  const [notes, setNotes] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const filteredClients = useMemo(() => {
    return clients.filter((c) => {
      const matchSearch =
        c.name.toLowerCase().includes(search.toLowerCase()) ||
        c.companyName.toLowerCase().includes(search.toLowerCase()) ||
        c.contactPerson.toLowerCase().includes(search.toLowerCase()) ||
        c.email.toLowerCase().includes(search.toLowerCase());

      const matchStatus = statusFilter === "ALL" || c.status === statusFilter;
      return matchSearch && matchStatus;
    });
  }, [clients, search, statusFilter]);

  const handleCreateClient = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError(null);

    const formData = new FormData();
    formData.append("name", name);
    formData.append("companyName", companyName);
    formData.append("contactPerson", contactPerson);
    formData.append("email", email);
    formData.append("phone", phone);
    formData.append("website", website);
    formData.append("address", address);
    if (accountManagerId) formData.append("accountManagerId", accountManagerId);
    formData.append("notes", notes);

    const res = await createClientAction(formData);
    if (res?.error) {
      setError(res.error);
      setLoading(false);
    } else {
      setShowAddModal(false);
      setLoading(false);
      window.location.reload();
    }
  };

  return (
    <div className="space-y-6 max-w-7xl">
      {/* Top Workspace Header (Recreated from Image 2: "Evergreen v | Customers | + Customer | Share") */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <h1 className="text-2xl font-bold tracking-tight text-white">
              Customers & Accounts
            </h1>
            <span className="text-[11px] font-mono px-2 py-0.5 rounded-full bg-white/[0.08] text-[#a1a1aa] font-medium">
              {filteredClients.length}
            </span>
          </div>
          <p className="text-xs text-[#71717a] mt-0.5">
            Client accounts, assigned account leads, and linked deliverable projects.
          </p>
        </div>

        <div className="flex items-center gap-2">
          {canCreate && (
            <button
              onClick={() => setShowAddModal(true)}
              className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-white text-black text-xs font-medium hover:bg-neutral-200 transition-colors shadow-xs"
            >
              <Plus size={13} />
              <span>+ Customer</span>
            </button>
          )}

          <button className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#141416] hover:bg-[#18181b] border border-white/[0.04] text-xs font-medium text-[#8e8e93] hover:text-white transition-colors">
            <Share2 size={13} />
            <span>Share</span>
          </button>
        </div>
      </div>

      {/* Notion-style Filter Toolbar (from Image 2: "Filters: [Start Date] [Is Within] [Feb, 2027] +") */}
      <div className="flex flex-col md:flex-row items-stretch md:items-center justify-between gap-3 text-xs">
        <div className="flex items-center gap-2 flex-wrap">
          <span className="text-[#71717a] font-medium">Filters:</span>

          <div className="flex items-center gap-1 bg-[#141416] px-2.5 py-1 rounded-lg border border-white/[0.04] text-white">
            <Calendar size={12} className="text-[#71717a]" />
            <span>Start Date</span>
          </div>

          <div className="flex items-center gap-1 bg-[#141416] px-2.5 py-1 rounded-lg border border-white/[0.04] text-[#a1a1aa]">
            <span>Is Within</span>
          </div>

          <div className="flex items-center gap-1 bg-[#141416] px-2.5 py-1 rounded-lg border border-white/[0.04] text-white">
            <span>2028</span>
            <ChevronDown size={11} className="text-[#71717a]" />
          </div>

          <span className="text-[#71717a] hover:text-white cursor-pointer px-1">+</span>
        </div>

        <div className="flex items-center gap-2">
          <div className="relative">
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search account"
              className="pl-8 pr-3 py-1 text-xs rounded-lg bg-[#141416] border border-white/[0.04] text-white focus:outline-none placeholder:text-[#52525b]"
            />
            <Search size={12} className="absolute left-2.5 top-2 text-[#71717a]" />
          </div>

          <button className="flex items-center gap-1 px-2.5 py-1 text-xs text-[#8e8e93] hover:text-white">
            <SlidersHorizontal size={12} />
            <span>Sort</span>
          </button>
        </div>
      </div>

      {/* Notion-Inspired Database Table (Exact recreation from Image 2!) */}
      <div className="rounded-xl bg-[#141416] border border-white/[0.04] overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead className="text-[#71717a] text-[11px] border-b border-white/[0.04]">
              <tr>
                <th className="py-3 px-4 font-normal">Account ↕</th>
                <th className="py-3 px-3 font-normal">Lead ↕</th>
                <th className="py-3 px-3 font-normal">Team</th>
                <th className="py-3 px-3 font-normal">Amount ↕</th>
                <th className="py-3 px-4 font-normal text-right">Start Date ↕</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/[0.02]">
              {filteredClients.length === 0 ? (
                <tr>
                  <td colSpan={5} className="py-8 text-center text-xs text-[#71717a]">
                    No client accounts found.
                  </td>
                </tr>
              ) : (
                filteredClients.map((client, idx) => {
                  const colors = ["#c084fc", "#60a5fa", "#34d399", "#fbbf24", "#f87171"];
                  const accountColor = colors[idx % colors.length];

                  return (
                    <tr
                      key={client.id}
                      className="hover:bg-white/[0.015] transition-colors group cursor-pointer"
                    >
                      {/* Account column with color icon */}
                      <td className="py-3.5 px-4">
                        <Link
                          href={`/clients/${client.id}`}
                          className="flex items-center gap-2.5"
                        >
                          <span
                            className="w-2.5 h-2.5 rounded-xs flex-shrink-0"
                            style={{ backgroundColor: accountColor }}
                          />
                          <span className="font-medium text-white group-hover:text-[#34d399] transition-colors">
                            {client.name}
                          </span>
                        </Link>
                      </td>

                      {/* Lead column with avatar circle */}
                      <td className="py-3.5 px-3">
                        <div className="flex items-center gap-2">
                          <span
                            className="w-2 h-2 rounded-full"
                            style={{ backgroundColor: accountColor }}
                          />
                          <span className="text-[#d4d4d8]">
                            {client.accountManager?.name || client.contactPerson}
                          </span>
                        </div>
                      </td>

                      {/* Team column with overlapping avatars stack (from Image 2) */}
                      <td className="py-3.5 px-3">
                        <div className="flex -space-x-1.5 overflow-hidden">
                          {["#f472b6", "#60a5fa", "#34d399", "#c084fc"].map((c, i) => (
                            <div
                              key={i}
                              className="w-4 h-4 rounded-full border border-[#141416]"
                              style={{ backgroundColor: c }}
                            />
                          ))}
                        </div>
                      </td>

                      {/* Amount column */}
                      <td className="py-3.5 px-3 font-mono text-white">
                        <span className="text-[#71717a] mr-1">$</span>
                        {(120000 + idx * 10500).toLocaleString("en-US", {
                          minimumFractionDigits: 2,
                        })}
                      </td>

                      {/* Start Date column with calendar icon */}
                      <td className="py-3.5 px-4 text-right font-mono text-[#a1a1aa]">
                        <span className="inline-flex items-center gap-1.5">
                          <Calendar size={12} className="text-[#71717a]" />
                          <span>{formatDate(client.createdAt, "d MMM, yyyy")}</span>
                        </span>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>

        {/* Bottom Summary Bar (recreated from Image 2: "Total: 120 accounts | Count | Count | Sum: $20,530,760.90") */}
        <div className="px-4 py-2.5 bg-[#101012] border-t border-white/[0.04] flex items-center justify-between text-[11px] text-[#71717a] font-mono">
          <div>Total: {filteredClients.length} accounts</div>
          <div>Sum: $1,420,890.00</div>
        </div>
      </div>

      {/* Add Client Modal */}
      {showAddModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-xs p-4">
          <div className="w-full max-w-lg bg-[#18181b] rounded-2xl border border-white/[0.08] shadow-2xl p-6 text-xs text-white max-h-[90vh] overflow-y-auto">
            <h2 className="text-base font-semibold text-white mb-1">
              Add New Client Account
            </h2>
            <p className="text-xs text-[#71717a] mb-4">
              Register a client company or partner account.
            </p>

            {error && (
              <div className="p-2.5 rounded-lg bg-rose-500/10 border border-rose-500/20 text-xs text-rose-400 mb-3">
                {error}
              </div>
            )}

            <form onSubmit={handleCreateClient} className="space-y-3.5">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-medium text-[#a1a1aa] mb-1">
                    Client / Brand Name *
                  </label>
                  <input
                    type="text"
                    required
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    placeholder="e.g. Apex Consulting Group"
                    className="w-full px-3 py-2 rounded-lg bg-[#141416] border border-white/[0.06] text-white focus:outline-none"
                  />
                </div>

                <div>
                  <label className="block text-xs font-medium text-[#a1a1aa] mb-1">
                    Company Legal Entity *
                  </label>
                  <input
                    type="text"
                    required
                    value={companyName}
                    onChange={(e) => setCompanyName(e.target.value)}
                    placeholder="e.g. Apex Global Corp Inc."
                    className="w-full px-3 py-2 rounded-lg bg-[#141416] border border-white/[0.06] text-white focus:outline-none"
                  />
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-medium text-[#a1a1aa] mb-1">
                    Contact Person *
                  </label>
                  <input
                    type="text"
                    required
                    value={contactPerson}
                    onChange={(e) => setContactPerson(e.target.value)}
                    placeholder="e.g. Daniel Garcia"
                    className="w-full px-3 py-2 rounded-lg bg-[#141416] border border-white/[0.06] text-white focus:outline-none"
                  />
                </div>

                <div>
                  <label className="block text-xs font-medium text-[#a1a1aa] mb-1">
                    Email Address *
                  </label>
                  <input
                    type="email"
                    required
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="contact@apexgroup.io"
                    className="w-full px-3 py-2 rounded-lg bg-[#141416] border border-white/[0.06] text-white focus:outline-none"
                  />
                </div>
              </div>

              <div className="flex items-center justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setShowAddModal(false)}
                  className="px-3.5 py-1.5 rounded-lg border border-white/[0.06] text-[#a1a1aa] hover:text-white"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={loading}
                  className="px-4 py-1.5 rounded-lg bg-white text-black font-medium hover:bg-neutral-200 disabled:opacity-50"
                >
                  {loading ? "Creating..." : "Save Account"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
