import { Routes, Route } from "react-router-dom";
import Nav from "./components/Nav";
import Landing from "./pages/Landing";
import BrandPortal from "./pages/BrandPortal";
import ConsumerScan from "./pages/ConsumerScan";
import Dashboard from "./pages/Dashboard";

export default function App() {
  return (
    <div className="min-h-screen bg-slate-950">
      <Nav />
      <Routes>
        <Route path="/" element={<Landing />} />
        <Route path="/brand" element={<BrandPortal />} />
        <Route path="/scan" element={<ConsumerScan />} />
        <Route path="/dashboard" element={<Dashboard />} />
      </Routes>
    </div>
  );
}
