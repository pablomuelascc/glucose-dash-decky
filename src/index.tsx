import {
  ButtonItem,
  DropdownItem,
  PanelSection,
  PanelSectionRow,
  SliderField,
  TextField,
  ToggleField,
  staticClasses,
} from "@decky/ui";
import { callable, definePlugin, useQuickAccessVisible } from "@decky/api";
import { useEffect, useState } from "react";
import { FaTint } from "react-icons/fa";

type Settings = {
  source: string; ns_url: string; ns_token: string; llu_email: string; llu_password: string;
  dx_user: string; dx_password: string; dx_region: string; xdrip_host: string;
  unit: string; low: number; high: number; enabled: boolean; mode: string;
  show_seconds: number; always_when_low: boolean; size: number;
  has_ns_token?: boolean; has_llu_password?: boolean; has_dx_password?: boolean;
};
type Status = { mgdl: number | null; time: number | null; direction: string | null; error: string | null; overlay_error: string | null };

const getSettings = callable<[], Settings>("get_settings");
const saveSettings = callable<[Partial<Settings>], Settings>("save_settings");
const getStatus = callable<[], Status>("get_status");
const refresh = callable<[], Status>("refresh");
const setMenuOpen = callable<[boolean], void>("set_menu_open");
const preview = callable<[], void>("preview");

// Spanish when Steam (or the system) is in Spanish, English otherwise.
const locale = String((window as any).LocalizationManager?.m_rgLocalesToUse?.[0] ?? navigator.language ?? "en");
const ES = /^(es|spanish|latam)/i.test(locale);
const t = (en: string, es: string) => (ES ? es : en);

const ARROWS: Record<string, string> = {
  DoubleUp: "⇈", SingleUp: "↑", FortyFiveUp: "↗", Flat: "→", FortyFiveDown: "↘", SingleDown: "↓", DoubleDown: "⇊",
};

// Mounted all the time (alwaysRender): hides the corner badge while the Quick Access Menu covers it.
function MenuWatcher() {
  const open = useQuickAccessVisible();
  useEffect(() => { setMenuOpen(open); }, [open]);
  return null;
}

function StatusRow({ s, unit }: { s: Status | null; unit: string }) {
  if (!s) return null;
  let text: string;
  if (s.mgdl != null && s.time != null) {
    const value = unit === "mmol" ? (s.mgdl / 18).toFixed(1) : String(s.mgdl);
    const min = Math.max(0, Math.floor((Date.now() - s.time) / 60000));
    text = `${value} ${ARROWS[s.direction ?? ""] ?? ""} · ${t(`${min} min ago`, `hace ${min} min`)}`;
  } else {
    text = t("No reading yet", "Aún sin lectura");
  }
  return (
    <PanelSectionRow>
      <div style={{ fontSize: "1.4em", fontWeight: "bold" }}>{text}</div>
      {s.error && <div style={{ color: "#ff9500", fontSize: "0.85em" }}>{s.error === "no network" ? t("The Deck has no network. Connect it to the phone's hotspot or the same Wi-Fi.", "La Deck no está en ninguna red. Conéctala a la zona Wi-Fi del móvil o a la misma Wi-Fi.") : s.error}</div>}
      {s.overlay_error && (
        <div style={{ color: "#ff3b30", fontSize: "0.85em" }}>{t("Overlay: ", "Superposición: ") + s.overlay_error}</div>
      )}
    </PanelSectionRow>
  );
}

function Content() {
  const [s, setS] = useState<Settings | null>(null);
  const [status, setStatus] = useState<Status | null>(null);
  const [draft, setDraft] = useState<Partial<Settings>>({});
  const [pasteError, setPasteError] = useState("");

  useEffect(() => {
    getSettings().then(setS);
    getStatus().then(setStatus);
    const id = setInterval(() => getStatus().then(setStatus), 10000);
    return () => clearInterval(id);
  }, []);
  if (!s) return null;

  const set = async (patch: Partial<Settings>) => setS(await saveSettings(patch));
  const text = (key: keyof Settings, label: string, password = false, hint = "") => (
    <PanelSectionRow>
      <TextField
        label={label}
        description={hint}
        bIsPassword={password}
        value={String(draft[key] ?? (password ? "" : s[key] ?? ""))}
        onChange={(e) => setDraft({ ...draft, [key]: e.target.value })}
      />
      <ButtonItem layout="below" onClick={async () => {
        // The on-screen keyboard has no paste key: read what was copied (e.g. in a Steam chat).
        try {
          const clip = (await navigator.clipboard.readText()).trim();
          if (clip) setDraft({ ...draft, [key]: clip });
          else setPasteError(t("The clipboard is empty", "No hay nada copiado"));
        } catch (e) {
          setPasteError(t("Can't read the clipboard: ", "No puedo leer lo copiado: ") + String(e));
        }
      }}>
        {t("Paste", "Pegar")}
      </ButtonItem>
      {pasteError && <div style={{ color: "#ff9500", fontSize: "0.8em" }}>{pasteError}</div>}
    </PanelSectionRow>
  );
  const saved = (has?: boolean) => (has ? t("Saved. Leave empty to keep it.", "Guardada. Déjala vacía para no cambiarla.") : "");

  return (
    <>
      <PanelSection title={t("Glucose", "Glucosa")}>
        <StatusRow s={status} unit={s.unit} />
        <PanelSectionRow>
          <ButtonItem layout="below" onClick={async () => { await preview(); setStatus(await refresh()); }}>
            {t("Check now and show it", "Mirar ahora y enseñarla")}
          </ButtonItem>
        </PanelSectionRow>
      </PanelSection>

      <PanelSection title={t("On screen", "En pantalla")}>
        <PanelSectionRow>
          <ToggleField label={t("Show glucose in the corner", "Ver la glucosa en la esquina")} checked={s.enabled}
            onChange={(v) => set({ enabled: v })} />
        </PanelSectionRow>
        <PanelSectionRow>
          <DropdownItem
            label={t("When", "Cuándo")}
            rgOptions={[
              { data: "always", label: t("Always", "Siempre") },
              { data: "5", label: t("Every 5 minutes", "Cada 5 minutos") },
              { data: "10", label: t("Every 10 minutes", "Cada 10 minutos") },
              { data: "15", label: t("Every 15 minutes", "Cada 15 minutos") },
            ]}
            selectedOption={s.mode}
            onChange={(o) => set({ mode: o.data })}
          />
        </PanelSectionRow>
        {s.mode !== "always" && (
          <>
            <PanelSectionRow>
              <SliderField label={t("Seconds on screen", "Segundos en pantalla")} value={s.show_seconds}
                min={5} max={30} step={5} showValue onChange={(v) => set({ show_seconds: v })} />
            </PanelSectionRow>
            <PanelSectionRow>
              <ToggleField label={t("Keep it on screen while low", "Dejarla fija si estoy bajo")} checked={s.always_when_low}
                onChange={(v) => set({ always_when_low: v })} />
            </PanelSectionRow>
          </>
        )}
        <PanelSectionRow>
          <SliderField label={t("Size", "Tamaño")} value={s.size} min={0.6} max={2} step={0.2} showValue
            onChange={(v) => set({ size: v })} />
        </PanelSectionRow>
      </PanelSection>

      <PanelSection title={t("Where the glucose comes from", "De dónde sale la glucosa")}>
        <PanelSectionRow>
          <DropdownItem
            label={t("Source", "Fuente")}
            rgOptions={[
              { data: "nightscout", label: "Nightscout" },
              { data: "librelinkup", label: "LibreLinkUp (FreeStyle Libre)" },
              { data: "dexcom", label: "Dexcom Share" },
              { data: "xdrip", label: t("xDrip+ / Juggluco (phone on the same Wi-Fi)", "xDrip+ / Juggluco (móvil en la misma WiFi)") },
            ]}
            selectedOption={s.source}
            onChange={(o) => { setDraft({}); set({ source: o.data }); }}
          />
        </PanelSectionRow>
        {s.source === "nightscout" && (
          <>
            {text("ns_url", t("Nightscout address", "Dirección de Nightscout"), false, "https://…")}
            {text("ns_token", t("Token or API secret (if your site needs one)", "Token o API secret (si tu web lo pide)"), true, saved(s.has_ns_token))}
          </>
        )}
        {s.source === "librelinkup" && (
          <>
            {text("llu_email", t("LibreLinkUp email (follower account)", "Email de LibreLinkUp (cuenta que sigue)"))}
            {text("llu_password", t("Password", "Contraseña"), true, saved(s.has_llu_password))}
          </>
        )}
        {s.source === "dexcom" && (
          <>
            {text("dx_user", t("Dexcom username", "Usuario de Dexcom"))}
            {text("dx_password", t("Password", "Contraseña"), true, saved(s.has_dx_password))}
            <PanelSectionRow>
              <DropdownItem
                label={t("Region", "Región")}
                rgOptions={[
                  { data: "ous", label: t("Europe / rest of the world", "Europa / resto del mundo") },
                  { data: "us", label: t("USA", "EE. UU.") },
                  { data: "jp", label: t("Japan", "Japón") },
                ]}
                selectedOption={s.dx_region}
                onChange={(o) => set({ dx_region: o.data })}
              />
            </PanelSectionRow>
          </>
        )}
        {s.source === "xdrip" && text("xdrip_host", t("Phone IP address", "IP del móvil"), false,
          t("xDrip+: Settings › Inter-app settings › xDrip Web Service ON and Open Web Service ON. Juggluco: Web server ON with the non-local option.",
            "xDrip+: Ajustes › Ajustes entre aplicaciones › Servicio web de xDrip y Abrir servicio web activados. Juggluco: Servidor web activado con la opción no local."))}
        <PanelSectionRow>
          <ButtonItem layout="below" onClick={async () => { await set(draft); setDraft({}); setStatus(await refresh()); }}>
            {t("Save and test", "Guardar y probar")}
          </ButtonItem>
        </PanelSectionRow>
      </PanelSection>

      <PanelSection title={t("Range", "Rango")}>
        <PanelSectionRow>
          <DropdownItem
            label={t("Units", "Unidades")}
            rgOptions={[{ data: "mgdl", label: "mg/dL" }, { data: "mmol", label: "mmol/L" }]}
            selectedOption={s.unit}
            onChange={(o) => set({ unit: o.data })}
          />
        </PanelSectionRow>
        <PanelSectionRow>
          <SliderField label={t("Low below (mg/dL)", "Baja por debajo de (mg/dL)")} value={s.low} min={55} max={100} step={5}
            showValue onChange={(v) => set({ low: v })} />
        </PanelSectionRow>
        <PanelSectionRow>
          <SliderField label={t("High above (mg/dL)", "Alta por encima de (mg/dL)")} value={s.high} min={140} max={260} step={10}
            showValue onChange={(v) => set({ high: v })} />
        </PanelSectionRow>
        <PanelSectionRow>
          <div style={{ fontSize: "0.8em", opacity: 0.7 }}>
            {t("Not a medical device. Don't make treatment decisions from it.",
              "No es un producto sanitario. No tomes decisiones de tratamiento con él.")}
          </div>
        </PanelSectionRow>
      </PanelSection>
    </>
  );
}

export default definePlugin(() => ({
  name: "Glucose Dash",
  titleView: <div className={staticClasses.Title}>Glucose Dash</div>,
  content: (
    <>
      <MenuWatcher />
      <Content />
    </>
  ),
  icon: <FaTint />,
  alwaysRender: true,
  onDismount() {
    setMenuOpen(false);
  },
}));
