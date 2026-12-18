import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Route, Routes } from "react-router-dom";
import "./index.css";
import Layout from "./components/Layout";
import { startSiteTranslator } from "./lib/languages";
import { LiveProvider } from "./lib/live";
import Approvals from "./pages/Approvals";
import Audit from "./pages/Audit";
import Buyer from "./pages/Buyer";
import Guide from "./pages/Guide";
import LeaderHome from "./pages/LeaderHome";
import Ledger from "./pages/Ledger";
import Operator from "./pages/Operator";
import OrderDetail from "./pages/OrderDetail";
import Payout from "./pages/Payout";
import Ranking from "./pages/Ranking";
import Settings from "./pages/Settings";
import Simulator from "./pages/Simulator";
import Trace from "./pages/Trace";

startSiteTranslator();

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <LiveProvider>
      <BrowserRouter>
        <Routes>
          <Route element={<Layout />}>
            <Route path="/" element={<LeaderHome />} />
            <Route path="/orders/:id" element={<OrderDetail />} />
            <Route path="/orders/:id/payout" element={<Payout />} />
            <Route path="/approvals" element={<Approvals />} />
            <Route path="/trace" element={<Trace />} />
            <Route path="/trace/:id" element={<Trace />} />
            <Route path="/ledger" element={<Ledger />} />
            <Route path="/ranking" element={<Ranking />} />
            <Route path="/audit" element={<Audit />} />
            <Route path="/buyer" element={<Buyer />} />
            <Route path="/operator" element={<Operator />} />
            <Route path="/simulator" element={<Simulator />} />
            <Route path="/settings" element={<Settings />} />
            <Route path="/guide" element={<Guide />} />
            <Route path="*" element={<LeaderHome />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </LiveProvider>
  </StrictMode>,
);
