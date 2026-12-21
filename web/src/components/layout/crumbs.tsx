import {
  createContext,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from "react";

type CrumbState = {
  label: string | null;
  setLabel: (label: string | null) => void;
};

const CrumbContext = createContext<CrumbState>({
  label: null,
  setLabel: () => {},
});

export function CrumbProvider({ children }: { children: ReactNode }) {
  const [label, setLabel] = useState<string | null>(null);
  return (
    <CrumbContext.Provider value={{ label, setLabel }}>
      {children}
    </CrumbContext.Provider>
  );
}

export function useCurrentCrumb() {
  return useContext(CrumbContext).label;
}

/** Detail pages call this with the entity name so the top bar shows "Agents / HR assistant". */
export function useCrumb(label: string | null | undefined) {
  const { setLabel } = useContext(CrumbContext);
  useEffect(() => {
    setLabel(label ?? null);
    return () => setLabel(null);
  }, [label, setLabel]);
}
