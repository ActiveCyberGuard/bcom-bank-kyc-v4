import React from "react";
import ReactDOM from "react-dom/client";
import App from "./App";
import { ToastProvider } from "./components/Toast";
import { AuthProvider } from "./hooks/useAuth";
import "./index.css";

const savedTheme = localStorage.getItem("bcom_theme");
document.documentElement.classList.toggle("dark", savedTheme ? savedTheme === "dark" : window.matchMedia("(prefers-color-scheme: dark)").matches);

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode><ToastProvider><AuthProvider><App /></AuthProvider></ToastProvider></React.StrictMode>,
);
const splash = document.getElementById("splash");
if (splash) { splash.style.opacity = "0"; setTimeout(() => splash.remove(), 400); }
