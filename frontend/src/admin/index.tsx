import { Navigate, Route, Routes } from "react-router";
import { Announce } from "./Announce";
import { Door } from "./Door";
import { More, Prices, PrivateAgenda } from "./More";
import { AdminPayments } from "./Payments";

export default function Admin() {
  return (
    <Routes>
      <Route index element={<Door />} />
      <Route path="payments" element={<AdminPayments />} />
      <Route path="announcement" element={<Announce />} />
      <Route path="more" element={<More />} />
      <Route path="prices" element={<Prices />} />
      <Route path="private" element={<PrivateAgenda />} />
      <Route path="*" element={<Navigate to="/admin" replace />} />
    </Routes>
  );
}
