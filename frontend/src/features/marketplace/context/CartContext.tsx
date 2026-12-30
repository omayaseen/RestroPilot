import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";

const CART_STORAGE_KEY = "restropilot_cart_v1";

export interface CartLineItem {
  lineKey: string;
  menuItemId: string;
  itemName: string;
  unitPrice: string;
  quantity: number;
  selectedOptionIds: string[];
  selectedOptionLabels: string[];
  itemNotes: string;
}

export interface CartBranchMeta {
  branchId: string;
  branchName: string;
  brandName: string;
  brandSlug: string;
  currencyCode: string;
}

export interface CartQrContext {
  qrToken: string;
  sessionToken: string;
  tableNumber: string;
  branchId: string;
}

export interface CartState {
  branch: CartBranchMeta | null;
  items: CartLineItem[];
  qrContext: CartQrContext | null;
}

interface CartContextValue {
  cart: CartState;
  itemCount: number;
  estimatedSubtotal: string;
  addItem: (
    branch: CartBranchMeta,
    item: Omit<CartLineItem, "lineKey">,
    options?: { replaceBranch?: boolean },
  ) => "added" | "branch_conflict";
  updateQuantity: (lineKey: string, quantity: number) => void;
  removeItem: (lineKey: string) => void;
  removeByMenuItemIds: (menuItemIds: string[]) => void;
  syncLinePrices: (updates: Array<{ lineIndex: number; unitPrice: string }>) => void;
  setQrContext: (ctx: CartQrContext | null) => void;
  clearQrContext: () => void;
  clearCart: () => void;
}

const EMPTY_CART: CartState = { branch: null, items: [], qrContext: null };
const CartContext = createContext<CartContextValue | null>(null);

function loadStoredCart(): CartState {
  try {
    const raw = window.localStorage.getItem(CART_STORAGE_KEY);
    if (!raw) return EMPTY_CART;
    const parsed = JSON.parse(raw) as CartState;
    if (!parsed || !Array.isArray(parsed.items)) return EMPTY_CART;
    return { ...parsed, qrContext: parsed.qrContext ?? null };
  } catch {
    return EMPTY_CART;
  }
}

function buildLineKey(menuItemId: string, optionIds: string[], notes: string): string {
  const sortedOpts = [...optionIds].sort().join(",");
  return `${menuItemId}|${sortedOpts}|${notes.trim()}`;
}

export function CartProvider({ children }: { children: ReactNode }) {
  const [cart, setCart] = useState<CartState>(() => loadStoredCart());

  useEffect(() => {
    try {
      window.localStorage.setItem(CART_STORAGE_KEY, JSON.stringify(cart));
    } catch {
      // Ignore storage quota errors
    }
  }, [cart]);

  const addItem = useCallback(
    (
      branch: CartBranchMeta,
      item: Omit<CartLineItem, "lineKey">,
      options?: { replaceBranch?: boolean },
    ): "added" | "branch_conflict" => {
      if (
        cart.branch &&
        cart.items.length > 0 &&
        cart.branch.branchId !== branch.branchId &&
        !options?.replaceBranch
      ) {
        return "branch_conflict";
      }

      const lineKey = buildLineKey(item.menuItemId, item.selectedOptionIds, item.itemNotes);
      setCart((prev) => {
        const isSameBranch =
          prev.branch?.branchId === branch.branchId && !options?.replaceBranch;
        const baseItems = isSameBranch ? prev.items : [];
        const existingIndex = baseItems.findIndex((i) => i.lineKey === lineKey);
        let nextItems: CartLineItem[];
        if (existingIndex >= 0) {
          nextItems = baseItems.map((i, idx) =>
            idx === existingIndex
              ? {
                  ...i,
                  quantity: Math.min(100, i.quantity + item.quantity),
                  unitPrice: item.unitPrice,
                }
              : i,
          );
        } else {
          nextItems = [...baseItems, { ...item, lineKey }];
        }
        return {
          branch,
          items: nextItems,
          qrContext:
            prev.qrContext && prev.qrContext.branchId === branch.branchId ? prev.qrContext : null,
        };
      });
      return "added";
    },
    [cart.branch, cart.items.length],
  );

  const updateQuantity = useCallback((lineKey: string, quantity: number) => {
    setCart((prev) => {
      if (quantity <= 0) {
        const remaining = prev.items.filter((i) => i.lineKey !== lineKey);
        return remaining.length === 0 ? EMPTY_CART : { ...prev, items: remaining };
      }
      return {
        ...prev,
        items: prev.items.map((i) =>
          i.lineKey === lineKey ? { ...i, quantity: Math.min(100, quantity) } : i,
        ),
      };
    });
  }, []);

  const removeItem = useCallback((lineKey: string) => {
    setCart((prev) => {
      const remaining = prev.items.filter((i) => i.lineKey !== lineKey);
      return remaining.length === 0 ? EMPTY_CART : { ...prev, items: remaining };
    });
  }, []);

  const removeByMenuItemIds = useCallback((menuItemIds: string[]) => {
    const idSet = new Set(menuItemIds);
    setCart((prev) => {
      const remaining = prev.items.filter((i) => !idSet.has(i.menuItemId));
      return remaining.length === 0 ? EMPTY_CART : { ...prev, items: remaining };
    });
  }, []);

  const syncLinePrices = useCallback(
    (updates: Array<{ lineIndex: number; unitPrice: string }>) => {
      setCart((prev) => {
        const nextItems = [...prev.items];
        for (const upd of updates) {
          if (nextItems[upd.lineIndex]) {
            nextItems[upd.lineIndex] = { ...nextItems[upd.lineIndex], unitPrice: upd.unitPrice };
          }
        }
        return { ...prev, items: nextItems };
      });
    },
    [],
  );

  const setQrContext = useCallback((ctx: CartQrContext | null) => {
    setCart((prev) => ({ ...prev, qrContext: ctx }));
  }, []);

  const clearQrContext = useCallback(() => {
    setCart((prev) => ({ ...prev, qrContext: null }));
  }, []);

  const clearCart = useCallback(() => {
    setCart((prev) => ({ ...EMPTY_CART, qrContext: prev.qrContext }));
  }, []);

  const itemCount = useMemo(
    () => cart.items.reduce((sum, i) => sum + i.quantity, 0),
    [cart.items],
  );

  const estimatedSubtotal = useMemo(() => {
    const total = cart.items.reduce((sum, i) => sum + Number(i.unitPrice) * i.quantity, 0);
    return total.toFixed(2);
  }, [cart.items]);

  const value = useMemo<CartContextValue>(
    () => ({
      cart,
      itemCount,
      estimatedSubtotal,
      addItem,
      updateQuantity,
      removeItem,
      removeByMenuItemIds,
      syncLinePrices,
      setQrContext,
      clearQrContext,
      clearCart,
    }),
    [
      cart,
      itemCount,
      estimatedSubtotal,
      addItem,
      updateQuantity,
      removeItem,
      removeByMenuItemIds,
      syncLinePrices,
      setQrContext,
      clearQrContext,
      clearCart,
    ],
  );

  return <CartContext.Provider value={value}>{children}</CartContext.Provider>;
}

export function useCart(): CartContextValue {
  const ctx = useContext(CartContext);
  if (!ctx) {
    throw new Error("useCart must be used inside CartProvider");
  }
  return ctx;
}
