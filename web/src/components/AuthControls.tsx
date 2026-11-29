"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { browserApi, type Schemas } from "@/lib/api";

type User = Schemas["SessionUser"];

const ROLE_LABEL: Record<User["role"], string> = { staff: "Staff", lead: "Lead", admin: "Admin" };

export function AuthControls() {
  const pathname = usePathname();
  const router = useRouter();
  const [user, setUser] = useState<User | null | undefined>(undefined);

  useEffect(() => {
    let live = true;
    browserApi
      .GET("/auth/me")
      .then(({ data }) => live && setUser(data ?? null))
      .catch(() => live && setUser(null));
    return () => {
      live = false;
    };
  }, [pathname]);

  async function logout() {
    await browserApi.POST("/auth/logout").catch(() => undefined);
    setUser(null);
    router.push("/login");
    router.refresh();
  }

  if (user === undefined) return <span className="ml-auto h-9 w-24 md:order-last" aria-hidden="true" />;
  if (user === null) {
    return (
      <Link href="/login" className="btn btn-ghost btn-sm ml-auto md:order-last">
        Log in
      </Link>
    );
  }
  return (
    <div className="ml-auto flex items-center gap-3 md:order-last">
      <span className="hidden text-right text-sm leading-tight sm:block">
        <span className="block font-medium">{user.name}</span>
        <span className="block text-muted">{ROLE_LABEL[user.role]}</span>
      </span>
      <button type="button" onClick={logout} className="btn btn-ghost btn-sm">
        Log out
      </button>
    </div>
  );
}
