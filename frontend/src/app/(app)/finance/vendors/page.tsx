import { redirect } from "next/navigation";

/** Suppliers are managed from supplier bills. */
export default function Vendors() {
  redirect("/finance/bills");
}
