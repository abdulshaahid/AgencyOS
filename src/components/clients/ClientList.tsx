"use client";

import React, { useState, useMemo } from "react";
import Link from "next/link";
import {
  Building2,
  Search,
  Plus,
  ExternalLink,
  ChevronRight,
  FolderKanban,
  Mail,
  Phone,
  Layers,
} from "lucide-react";
import { createClientAction } from "@/lib/clients/actions";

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
    <div className="space-y-6">
      {/* Page Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-[#202020] dark:text-neutral-100">
            Clients & Accounts
          </h1>
          <p className="text-xs text-[#888888] mt-1">
            Client accounts, assigned account leads, and linked deliverable projects.
          </p>
        </div>

        {canCreate && (
          <button
            onClick={() => setShowAddModal(true)}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#202020] dark:bg-white text-white dark:text-[#202020] text-xs font-medium hover:opacity-90 transition-opacity shadow-xs"
          >
            <Plus size={14} />
            <span>Add Client</span>
          </button>
        )}
      </div>

      {/* Filter and Search Bar */}
      <div className="flex flex-col sm:flex-row items-stretch sm:items-center justify-between gap-3 p-3 rounded-lg border border-[#EAEAEA] dark:border-[#303030] bg-[#FAFAF9] dark:bg-[#1E1E1E]">
        <div className="relative flex-1">
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search by client name, company, or contact person..."
            className="w-full pl-9 pr-3 py-1.5 text-xs rounded-md border border-[#EAEAEA] dark:border-[#333333] bg-white dark:bg-[#191919] focus:outline-none focus:border-[#202020] dark:focus:border-white transition-colors"
          />
          <Search className="absolute left-2.5 top-2 text-[#888888]" size={14} />
        </div>

        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="px-2.5 py-1.5 text-xs rounded-md border border-[#EAEAEA] dark:border-[#333333] bg-white dark:bg-[#191919] text-neutral-700 dark:text-neutral-300 focus:outline-none"
        >
          <option value="ALL">All Statuses</option>
          <option value="ACTIVE">Active</option>
          <option value="INACTIVE">Inactive</option>
          <option value="LEAD">Lead</option>
        </select>
      </div>

      {/* Client Table */}
      <div className="rounded-lg border border-[#EAEAEA] dark:border-[#303030] bg-white dark:bg-[#1E1E1E] overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead className="bg-[#FAFAF9] dark:bg-[#171717] text-[#888888] uppercase tracking-wider text-[10px] border-b border-[#EAEAEA] dark:border-[#303030]">
              <tr>
                <th className="py-2.5 px-4 font-medium">Client / Brand</th>
                <th className="py-2.5 px-3 font-medium">Company Entity</th>
                <th className="py-2.5 px-3 font-medium">Contact Person</th>
                <th className="py-2.5 px-3 font-medium">Account Lead</th>
                <th className="py-2.5 px-3 font-medium text-center">Active Projects</th>
                <th className="py-2.5 px-3 font-medium">Status</th>
                <th className="py-2.5 px-4 font-medium text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#EAEAEA]/80 dark:divide-[#303030]/80">
              {filteredClients.length === 0 ? (
                <tr>
                  <td colSpan={7} className="py-8 text-center text-xs text-[#888888]">
                    No clients found matching the search.
                  </td>
                </tr>
              ) : (
                filteredClients.map((c) => (
                  <tr
                    key={c.id}
                    className="hover:bg-black/2 dark:hover:bg-white/2 transition-colors group"
                  >
                    <td className="py-3 px-4">
                      <Link
                        href={`/clients/${c.id}`}
                        className="font-semibold text-[#202020] dark:text-neutral-100 hover:text-[#2CCB8F] transition-colors"
                      >
                        {c.name}
                      </Link>
                      <div className="text-[11px] text-[#888888]">{c.email}</div>
                    </td>

                    <td className="py-3 px-3 text-[#666666] dark:text-[#999999]">
                      {c.companyName}
                    </td>

                    <td className="py-3 px-3 text-[#202020] dark:text-neutral-200">
                      {c.contactPerson}
                    </td>

                    <td className="py-3 px-3">
                      {c.accountManager ? (
                        <div className="flex items-center gap-1.5">
                          <div className="w-5 h-5 rounded-full overflow-hidden bg-neutral-200 dark:bg-neutral-800 flex items-center justify-center font-bold text-[9px]">
                            {c.accountManager.avatar ? (
                              <img src={c.accountManager.avatar} alt={c.accountManager.name} className="w-full h-full object-cover" />
                            ) : (
                              c.accountManager.name.charAt(0)
                            )}
                          </div>
                          <span className="text-[#202020] dark:text-neutral-300 font-medium">
                            {c.accountManager.name}
                          </span>
                        </div>
                      ) : (
                        <span className="text-[#888888] italic">Unassigned</span>
                      )}
                    </td>

                    <td className="py-3 px-3 text-center">
                      <span className="px-2 py-0.5 rounded-full bg-blue-50 text-blue-700 dark:bg-blue-950/40 dark:text-blue-300 font-medium">
                        {c.projects.length}
                      </span>
                    </td>

                    <td className="py-3 px-3">
                      <span className="text-[10px] px-1.5 py-0.5 rounded bg-emerald-50 text-emerald-700 dark:bg-emerald-950/40 dark:text-emerald-300 font-semibold uppercase">
                        {c.status}
                      </span>
                    </td>

                    <td className="py-3 px-4 text-right">
                      <Link
                        href={`/clients/${c.id}`}
                        className="inline-flex items-center gap-1 text-[11px] text-[#888888] hover:text-[#202020] dark:hover:text-white"
                      >
                        <span>Workspace</span>
                        <ChevronRight size={12} />
                      </Link>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Add Client Modal */}
      {showAddModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 backdrop-blur-xs p-4">
          <div className="w-full max-w-lg bg-white dark:bg-[#202020] rounded-xl border border-[#EAEAEA] dark:border-[#303030] shadow-2xl p-6 max-h-[90vh] overflow-y-auto">
            <h2 className="text-base font-semibold text-[#202020] dark:text-neutral-100 mb-1">
              Add New Client
            </h2>
            <p className="text-xs text-[#888888] mb-4">
              Register a client company or partner account.
            </p>

            {error && (
              <div className="p-2.5 rounded-md bg-red-50 text-red-700 border border-red-200 text-xs mb-3">
                {error}
              </div>
            )}

            <form onSubmit={handleCreateClient} className="space-y-3.5">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-medium text-neutral-700 dark:text-neutral-300 mb-1">
                    Client / Brand Name *
                  </label>
                  <input
                    type="text"
                    required
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    placeholder="e.g. Apex Global Logistics"
                    className="w-full px-3 py-1.5 text-xs rounded-lg border border-[#EAEAEA] dark:border-[#333333] bg-[#FAFAF9] dark:bg-[#191919] focus:outline-none"
                  />
                </div>

                <div>
                  <label className="block text-xs font-medium text-neutral-700 dark:text-neutral-300 mb-1">
                    Company Registered Name *
                  </label>
                  <input
                    type="text"
                    required
                    value={companyName}
                    onChange={(e) => setCompanyName(e.target.value)}
                    placeholder="e.g. Apex Logistics Corp Inc."
                    className="w-full px-3 py-1.5 text-xs rounded-lg border border-[#EAEAEA] dark:border-[#333333] bg-[#FAFAF9] dark:bg-[#191919] focus:outline-none"
                  />
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-medium text-neutral-700 dark:text-neutral-300 mb-1">
                    Contact Person *
                  </label>
                  <input
                    type="text"
                    required
                    value={contactPerson}
                    onChange={(e) => setContactPerson(e.target.value)}
                    placeholder="e.g. Sarah Jenkins"
                    className="w-full px-3 py-1.5 text-xs rounded-lg border border-[#EAEAEA] dark:border-[#333333] bg-[#FAFAF9] dark:bg-[#191919] focus:outline-none"
                  />
                </div>

                <div>
                  <label className="block text-xs font-medium text-neutral-700 dark:text-neutral-300 mb-1">
                    Email Address *
                  </label>
                  <input
                    type="email"
                    required
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="contact@apexlogistics.com"
                    className="w-full px-3 py-1.5 text-xs rounded-lg border border-[#EAEAEA] dark:border-[#333333] bg-[#FAFAF9] dark:bg-[#191919] focus:outline-none"
                  />
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-medium text-neutral-700 dark:text-neutral-300 mb-1">
                    Phone Number
                  </label>
                  <input
                    type="text"
                    value={phone}
                    onChange={(e) => setPhone(e.target.value)}
                    placeholder="+1 (555) 019-3322"
                    className="w-full px-3 py-1.5 text-xs rounded-lg border border-[#EAEAEA] dark:border-[#333333] bg-[#FAFAF9] dark:bg-[#191919] focus:outline-none"
                  />
                </div>

                <div>
                  <label className="block text-xs font-medium text-neutral-700 dark:text-neutral-300 mb-1">
                    Website URL
                  </label>
                  <input
                    type="url"
                    value={website}
                    onChange={(e) => setWebsite(e.target.value)}
                    placeholder="https://apexlogistics.com"
                    className="w-full px-3 py-1.5 text-xs rounded-lg border border-[#EAEAEA] dark:border-[#333333] bg-[#FAFAF9] dark:bg-[#191919] focus:outline-none"
                  />
                </div>
              </div>

              <div>
                <label className="block text-xs font-medium text-neutral-700 dark:text-neutral-300 mb-1">
                  Assigned Account Manager
                </label>
                <select
                  value={accountManagerId}
                  onChange={(e) => setAccountManagerId(e.target.value)}
                  className="w-full px-3 py-1.5 text-xs rounded-lg border border-[#EAEAEA] dark:border-[#333333] bg-[#FAFAF9] dark:bg-[#191919] focus:outline-none"
                >
                  <option value="">-- Select Manager --</option>
                  {managers.map((m) => (
                    <option key={m.id} value={m.id}>
                      {m.name} ({m.email})
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="block text-xs font-medium text-neutral-700 dark:text-neutral-300 mb-1">
                  Notes & Special Instructions
                </label>
                <textarea
                  rows={2}
                  value={notes}
                  onChange={(e) => setNotes(e.target.value)}
                  placeholder="Billing terms, communication preference, key SLA targets..."
                  className="w-full px-3 py-1.5 text-xs rounded-lg border border-[#EAEAEA] dark:border-[#333333] bg-[#FAFAF9] dark:bg-[#191919] focus:outline-none"
                />
              </div>

              <div className="flex items-center justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setShowAddModal(false)}
                  className="px-3 py-1.5 rounded-lg border border-[#EAEAEA] dark:border-[#303030] text-xs font-medium text-neutral-700 dark:text-neutral-300 hover:bg-black/5 dark:hover:bg-white/5"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={loading}
                  className="px-3.5 py-1.5 rounded-lg bg-[#202020] dark:bg-white text-white dark:text-[#202020] text-xs font-medium hover:opacity-90 disabled:opacity-50"
                >
                  {loading ? "Creating..." : "Save Client"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
