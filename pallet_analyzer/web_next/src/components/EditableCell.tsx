import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { memo } from "react";

type ConditionValue = "new" | "used" | "refurbished" | "for_parts" | "unknown" | null;
type PricingMode = "median" | "conservative" | "custom";

type EditableCellProps = {
  condition: ConditionValue;
  pricingMode: PricingMode;
  customPrice: number | null;
  disabled?: boolean;
  onChangeCondition: (next: ConditionValue) => void;
  onChangePricingMode: (next: PricingMode) => void;
  onChangeCustomPrice: (next: number | null) => void;
};

export const EditableCell = memo(function EditableCell({
  condition,
  pricingMode,
  customPrice,
  disabled = false,
  onChangeCondition,
  onChangePricingMode,
  onChangeCustomPrice
}: EditableCellProps) {
  return (
    <div className="flex items-center gap-2">
      <Select
        disabled={disabled}
        value={condition ?? "unknown"}
        onChange={(e) => onChangeCondition((e.target.value || "unknown") as ConditionValue)}
        className="h-8 w-[110px] text-xs"
      >
        <option value="new">new</option>
        <option value="used">used</option>
        <option value="refurbished">refurbished</option>
        <option value="for_parts">for parts</option>
        <option value="unknown">unknown</option>
      </Select>
      <Select
        disabled={disabled}
        value={pricingMode}
        onChange={(e) => onChangePricingMode(e.target.value as PricingMode)}
        className="h-8 w-[120px] text-xs"
      >
        <option value="median">median</option>
        <option value="conservative">conservative</option>
        <option value="custom">custom</option>
      </Select>
      {pricingMode === "custom" ? (
        <Input
          disabled={disabled}
          type="number"
          min={0}
          step="0.01"
          className="h-8 w-[110px] text-xs"
          value={customPrice ?? ""}
          onChange={(e) => {
            const raw = e.target.value.trim();
            if (!raw) {
              onChangeCustomPrice(null);
              return;
            }
            const n = Number(raw);
            onChangeCustomPrice(Number.isFinite(n) ? n : null);
          }}
        />
      ) : null}
    </div>
  );
});
