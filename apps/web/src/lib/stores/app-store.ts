import { create } from "zustand";

interface AppState {
  sidebarOpen: boolean;
  chatPanelOpen: boolean;
  commandPaletteOpen: boolean;
  currentProjectId: string | null;
  currentOrgId: string | null;
  selectedWorkflowId: string | null;
  selectedStructureId: string | null;
  toggleSidebar: () => void;
  toggleChatPanel: () => void;
  toggleCommandPalette: () => void;
  setSidebarOpen: (open: boolean) => void;
  setChatPanelOpen: (open: boolean) => void;
  setCommandPaletteOpen: (open: boolean) => void;
  setCurrentProject: (id: string | null) => void;
  setCurrentOrg: (id: string | null) => void;
  setSelectedWorkflowId: (id: string | null) => void;
  setSelectedStructureId: (id: string | null) => void;
}

export const useAppStore = create<AppState>((set) => ({
  sidebarOpen: true,
  chatPanelOpen: false,
  commandPaletteOpen: false,
  currentProjectId: null,
  currentOrgId: null,
  selectedWorkflowId: null,
  selectedStructureId: null,
  toggleSidebar: () => set((state) => ({ sidebarOpen: !state.sidebarOpen })),
  toggleChatPanel: () =>
    set((state) => ({ chatPanelOpen: !state.chatPanelOpen })),
  toggleCommandPalette: () =>
    set((state) => ({ commandPaletteOpen: !state.commandPaletteOpen })),
  setSidebarOpen: (open) => set({ sidebarOpen: open }),
  setChatPanelOpen: (open) => set({ chatPanelOpen: open }),
  setCommandPaletteOpen: (open) => set({ commandPaletteOpen: open }),
  setCurrentProject: (id) => set({ currentProjectId: id }),
  setCurrentOrg: (id) => set({ currentOrgId: id }),
  setSelectedWorkflowId: (id) => set({ selectedWorkflowId: id }),
  setSelectedStructureId: (id) => set({ selectedStructureId: id }),
}));
