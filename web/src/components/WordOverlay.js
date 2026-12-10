import { jsx as _jsx } from "react/jsx-runtime";
/** Word boxes are stored in original pixel coordinates, so they are laid out
 *  as percentages and stay aligned at every viewport width. */
export default function WordOverlay({ words, pageWidth, pageHeight, show }) {
    if (!show || pageWidth === 0 || pageHeight === 0)
        return null;
    return (_jsx("div", { className: "pointer-events-none absolute inset-0", "aria-hidden": "true", "data-testid": "word-overlay", children: words.map((word, index) => (_jsx("span", { "data-testid": "word-box", className: "absolute rounded-[2px] border border-vermilion/70 bg-vermilion/10", style: {
                left: `${(word.x / pageWidth) * 100}%`,
                top: `${(word.y / pageHeight) * 100}%`,
                width: `${(word.w / pageWidth) * 100}%`,
                height: `${(word.h / pageHeight) * 100}%`,
            } }, `${word.page}-${index}-${word.x}-${word.y}`))) }));
}
