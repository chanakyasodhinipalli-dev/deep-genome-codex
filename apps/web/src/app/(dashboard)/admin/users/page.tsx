"use client";

import { useState, useCallback } from "react";
import {
  Users,
  Search,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  Loader2,
  AlertCircle,
  X,
  Shield,
  UserPlus,
  Mail,
} from "lucide-react";
import { cn, formatDate } from "@/lib/utils";
import {
  useAdminUsers,
  useUpdateUserRole,
  useUpdateUserStatus,
  useInviteUser,
  type UserRole,
  type UserStatus,
} from "@/lib/api/admin-console";
import { LoadingScreen } from "@/components/shared/LoadingScreen";
import { EmptyState } from "@/components/shared/EmptyState";

const ROLES: { value: UserRole; label: string }[] = [
  { value: "owner", label: "Owner" },
  { value: "admin", label: "Admin" },
  { value: "member", label: "Member" },
  { value: "viewer", label: "Viewer" },
];

const ROLE_COLORS: Record<UserRole, string> = {
  owner:
    "bg-purple-100 text-purple-700 dark:bg-purple-900/30 dark:text-purple-400",
  admin:
    "bg-blue-100 text-blue-700 dark:bg-blue-900/30 dark:text-blue-400",
  member:
    "bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400",
  viewer:
    "bg-surface-100 text-surface-600 dark:bg-surface-800 dark:text-surface-400",
};

export default function AdminUsersPage() {
  const [page, setPage] = useState(1);
  const [searchQuery, setSearchQuery] = useState("");
  const [roleFilter, setRoleFilter] = useState<UserRole | "">("");
  const [statusFilter, setStatusFilter] = useState<UserStatus | "">("");
  const [showInviteModal, setShowInviteModal] = useState(false);
  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteRole, setInviteRole] = useState<UserRole>("member");
  const [editingRoleUserId, setEditingRoleUserId] = useState<string | null>(
    null
  );

  const { data, isLoading } = useAdminUsers(page, {
    search: searchQuery || undefined,
    role: roleFilter || undefined,
    status: statusFilter || undefined,
  });

  const updateRole = useUpdateUserRole();
  const updateStatus = useUpdateUserStatus();
  const inviteUser = useInviteUser();

  const handleRoleChange = useCallback(
    (userId: string, role: UserRole) => {
      updateRole.mutate(
        { userId, role },
        { onSuccess: () => setEditingRoleUserId(null) }
      );
    },
    [updateRole]
  );

  const handleStatusToggle = useCallback(
    (userId: string, currentStatus: UserStatus) => {
      const newStatus: UserStatus =
        currentStatus === "active" ? "inactive" : "active";
      updateStatus.mutate({ userId, status: newStatus });
    },
    [updateStatus]
  );

  const handleInvite = useCallback(
    (e: React.FormEvent) => {
      e.preventDefault();
      if (!inviteEmail.trim()) return;
      inviteUser.mutate(
        { email: inviteEmail, role: inviteRole },
        {
          onSuccess: () => {
            setShowInviteModal(false);
            setInviteEmail("");
            setInviteRole("member");
          },
        }
      );
    },
    [inviteEmail, inviteRole, inviteUser]
  );

  if (isLoading) {
    return <LoadingScreen fullPage={false} message="Loading users..." />;
  }

  return (
    <div className="space-y-6 animate-fade-in">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-[var(--dgr-text)]">
            User Management
          </h1>
          <p className="mt-1 text-sm text-[var(--dgr-text-secondary)]">
            Manage team members, roles, and access.
          </p>
        </div>
        <button
          onClick={() => setShowInviteModal(true)}
          className="flex items-center gap-2 rounded-lg bg-primary-700 px-4 py-2.5 text-sm font-medium text-white transition-colors hover:bg-primary-600"
        >
          <UserPlus className="h-4 w-4" />
          Invite User
        </button>
      </div>

      {/* Filters */}
      <div className="flex flex-wrap items-center gap-3">
        <div className="relative flex-1 min-w-[200px] max-w-sm">
          <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[var(--dgr-text-secondary)]" />
          <input
            type="text"
            value={searchQuery}
            onChange={(e) => {
              setSearchQuery(e.target.value);
              setPage(1);
            }}
            placeholder="Search by name or email..."
            className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] pl-9 pr-3 py-2 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
          />
        </div>
        <div className="relative">
          <select
            value={roleFilter}
            onChange={(e) => {
              setRoleFilter(e.target.value as UserRole | "");
              setPage(1);
            }}
            className="appearance-none rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 pr-8 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
          >
            <option value="">All Roles</option>
            {ROLES.map((r) => (
              <option key={r.value} value={r.value}>
                {r.label}
              </option>
            ))}
          </select>
          <ChevronDown className="absolute right-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-[var(--dgr-text-secondary)] pointer-events-none" />
        </div>
        <div className="relative">
          <select
            value={statusFilter}
            onChange={(e) => {
              setStatusFilter(e.target.value as UserStatus | "");
              setPage(1);
            }}
            className="appearance-none rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 pr-8 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
          >
            <option value="">All Status</option>
            <option value="active">Active</option>
            <option value="inactive">Inactive</option>
            <option value="suspended">Suspended</option>
          </select>
          <ChevronDown className="absolute right-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-[var(--dgr-text-secondary)] pointer-events-none" />
        </div>
      </div>

      {/* Users table */}
      {!data || data.items.length === 0 ? (
        <EmptyState
          icon={Users}
          title="No users found"
          description="No users match the current filters. Try adjusting your search or invite new team members."
          action={{
            label: "Invite User",
            onClick: () => setShowInviteModal(true),
          }}
        />
      ) : (
        <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-[var(--dgr-border)] bg-surface-50 dark:bg-surface-900/50">
                  <th className="px-4 py-3 text-left text-xs font-medium text-[var(--dgr-text-secondary)]">
                    User
                  </th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-[var(--dgr-text-secondary)]">
                    Role
                  </th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-[var(--dgr-text-secondary)]">
                    Status
                  </th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-[var(--dgr-text-secondary)]">
                    MFA
                  </th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-[var(--dgr-text-secondary)]">
                    Last Login
                  </th>
                  <th className="px-4 py-3 text-right text-xs font-medium text-[var(--dgr-text-secondary)]">
                    Actions
                  </th>
                </tr>
              </thead>
              <tbody>
                {data.items.map((user) => (
                  <tr
                    key={user.id}
                    className="border-b border-[var(--dgr-border)] last:border-0"
                  >
                    <td className="px-4 py-3">
                      <div className="flex items-center gap-3">
                        <div className="flex h-8 w-8 items-center justify-center rounded-full bg-primary-100 text-xs font-semibold text-primary-700 dark:bg-primary-900/30 dark:text-primary-400">
                          {user.name
                            .split(" ")
                            .map((n) => n[0])
                            .join("")
                            .slice(0, 2)
                            .toUpperCase()}
                        </div>
                        <div>
                          <p className="font-medium text-[var(--dgr-text)]">
                            {user.name}
                          </p>
                          <p className="text-xs text-[var(--dgr-text-secondary)]">
                            {user.email}
                          </p>
                        </div>
                      </div>
                    </td>
                    <td className="px-4 py-3">
                      {editingRoleUserId === user.id ? (
                        <div className="flex items-center gap-1">
                          <select
                            defaultValue={user.role}
                            onChange={(e) =>
                              handleRoleChange(
                                user.id,
                                e.target.value as UserRole
                              )
                            }
                            className="rounded border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-2 py-1 text-xs text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none"
                          >
                            {ROLES.map((r) => (
                              <option key={r.value} value={r.value}>
                                {r.label}
                              </option>
                            ))}
                          </select>
                          <button
                            onClick={() => setEditingRoleUserId(null)}
                            className="rounded p-1 text-[var(--dgr-text-secondary)] hover:bg-surface-100 dark:hover:bg-surface-800"
                          >
                            <X className="h-3 w-3" />
                          </button>
                        </div>
                      ) : (
                        <button
                          onClick={() => setEditingRoleUserId(user.id)}
                          className={cn(
                            "rounded-full px-2.5 py-0.5 text-xs font-medium",
                            ROLE_COLORS[user.role]
                          )}
                        >
                          {user.role}
                        </button>
                      )}
                    </td>
                    <td className="px-4 py-3">
                      <span
                        className={cn(
                          "rounded-full px-2.5 py-0.5 text-xs font-medium",
                          user.status === "active" &&
                            "bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400",
                          user.status === "inactive" &&
                            "bg-surface-100 text-surface-600 dark:bg-surface-800 dark:text-surface-400",
                          user.status === "suspended" &&
                            "bg-red-100 text-red-700 dark:bg-red-900/30 dark:text-red-400"
                        )}
                      >
                        {user.status}
                      </span>
                    </td>
                    <td className="px-4 py-3">
                      {user.mfaEnabled ? (
                        <Shield className="h-4 w-4 text-green-500" />
                      ) : (
                        <span className="text-xs text-[var(--dgr-text-secondary)]">
                          Off
                        </span>
                      )}
                    </td>
                    <td className="px-4 py-3 text-xs text-[var(--dgr-text-secondary)]">
                      {user.lastLoginAt
                        ? formatDate(user.lastLoginAt)
                        : "Never"}
                    </td>
                    <td className="px-4 py-3 text-right">
                      <button
                        onClick={() =>
                          handleStatusToggle(user.id, user.status)
                        }
                        disabled={updateStatus.isPending}
                        className={cn(
                          "rounded-lg px-3 py-1.5 text-xs font-medium transition-colors disabled:opacity-50",
                          user.status === "active"
                            ? "border border-red-300 text-red-600 hover:bg-red-50 dark:border-red-700 dark:text-red-400 dark:hover:bg-red-900/20"
                            : "border border-green-300 text-green-600 hover:bg-green-50 dark:border-green-700 dark:text-green-400 dark:hover:bg-green-900/20"
                        )}
                      >
                        {user.status === "active" ? "Deactivate" : "Activate"}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {/* Pagination */}
          {data.total > data.pageSize && (
            <div className="flex items-center justify-between border-t border-[var(--dgr-border)] px-4 py-3">
              <p className="text-xs text-[var(--dgr-text-secondary)]">
                Showing {(page - 1) * data.pageSize + 1} to{" "}
                {Math.min(page * data.pageSize, data.total)} of {data.total}
              </p>
              <div className="flex items-center gap-1">
                <button
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                  disabled={page === 1}
                  className="rounded-lg p-1.5 text-[var(--dgr-text-secondary)] hover:bg-surface-100 disabled:opacity-50 dark:hover:bg-surface-800"
                >
                  <ChevronLeft className="h-4 w-4" />
                </button>
                <span className="px-2 text-xs text-[var(--dgr-text)]">
                  Page {page}
                </span>
                <button
                  onClick={() => setPage((p) => p + 1)}
                  disabled={!data.hasMore}
                  className="rounded-lg p-1.5 text-[var(--dgr-text-secondary)] hover:bg-surface-100 disabled:opacity-50 dark:hover:bg-surface-800"
                >
                  <ChevronRight className="h-4 w-4" />
                </button>
              </div>
            </div>
          )}
        </div>
      )}

      {/* Invite Modal */}
      {showInviteModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 animate-fade-in">
          <div className="relative w-full max-w-md rounded-2xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-6 shadow-2xl animate-slide-up">
            <button
              onClick={() => setShowInviteModal(false)}
              className="absolute right-4 top-4 rounded-lg p-1.5 text-[var(--dgr-text-secondary)] hover:bg-surface-100 dark:hover:bg-surface-800"
            >
              <X className="h-5 w-5" />
            </button>
            <h2 className="text-lg font-semibold text-[var(--dgr-text)]">
              Invite User
            </h2>
            <form onSubmit={handleInvite} className="mt-4 space-y-4">
              <div>
                <label className="block text-sm font-medium text-[var(--dgr-text)]">
                  Email Address
                </label>
                <div className="relative mt-1">
                  <Mail className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[var(--dgr-text-secondary)]" />
                  <input
                    type="email"
                    value={inviteEmail}
                    onChange={(e) => setInviteEmail(e.target.value)}
                    required
                    autoFocus
                    className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] pl-9 pr-3 py-2 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
                    placeholder="user@example.com"
                  />
                </div>
              </div>
              <div>
                <label className="block text-sm font-medium text-[var(--dgr-text)]">
                  Role
                </label>
                <div className="relative mt-1">
                  <select
                    value={inviteRole}
                    onChange={(e) =>
                      setInviteRole(e.target.value as UserRole)
                    }
                    className="w-full appearance-none rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 pr-8 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
                  >
                    {ROLES.map((r) => (
                      <option key={r.value} value={r.value}>
                        {r.label}
                      </option>
                    ))}
                  </select>
                  <ChevronDown className="absolute right-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-[var(--dgr-text-secondary)] pointer-events-none" />
                </div>
              </div>
              <div className="flex justify-end gap-3">
                <button
                  type="button"
                  onClick={() => setShowInviteModal(false)}
                  className="rounded-lg border border-[var(--dgr-border)] px-4 py-2 text-sm font-medium text-[var(--dgr-text)] hover:bg-surface-100 dark:hover:bg-surface-800"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={inviteUser.isPending}
                  className="rounded-lg bg-primary-700 px-4 py-2 text-sm font-medium text-white hover:bg-primary-600 disabled:opacity-50"
                >
                  {inviteUser.isPending ? (
                    <Loader2 className="inline h-4 w-4 animate-spin mr-1" />
                  ) : null}
                  Send Invite
                </button>
              </div>
              {inviteUser.isError && (
                <div className="flex items-center gap-2 rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700 dark:bg-red-900/20 dark:text-red-400">
                  <AlertCircle className="h-4 w-4 shrink-0" />
                  Failed to send invitation. Please try again.
                </div>
              )}
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
