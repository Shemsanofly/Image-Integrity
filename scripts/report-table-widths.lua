-- Pandoc filter used by scripts/build_report.sh: size table columns in proportion to their content
-- (pipe tables otherwise get equal widths in Word, which wastes space on short columns like "ID").
local CHARS_PER_LINE = 66   -- approximate characters across the text width (calibrated on the rendered PDF)
local MAX_WORD_SHARE = 0.30 -- a single long identifier may not claim more than this share

local function measure(cell)
  local text = pandoc.utils.stringify(cell.contents)
  local longest = 0
  for word in text:gmatch("%S+") do longest = math.max(longest, #word) end
  return math.min(#text, 48), longest
end

function Table(tbl)
  local n = #tbl.colspecs
  if n < 2 then return nil end
  local weight, word = {}, {}
  for i = 1, n do weight[i], word[i] = 3, 1 end
  local function scan(rows)
    for _, row in ipairs(rows) do
      for i, cell in ipairs(row.cells) do
        if i <= n then
          local len, longest = measure(cell)
          weight[i] = math.max(weight[i], len)
          word[i] = math.max(word[i], longest)
        end
      end
    end
  end
  scan(tbl.head.rows)
  for _, body in ipairs(tbl.bodies) do scan(body.body) end

  -- Minimum share: room for the longest unbreakable word (capped), then distribute the rest by weight.
  local minimum, reserved, free_weight = {}, 0, 0
  for i = 1, n do
    minimum[i] = math.min((word[i] + 2) / CHARS_PER_LINE, MAX_WORD_SHARE)
    reserved = reserved + minimum[i]
    free_weight = free_weight + weight[i]
  end
  local spare = math.max(0, 1 - reserved)
  for i = 1, n do
    tbl.colspecs[i] = { tbl.colspecs[i][1], minimum[i] + spare * weight[i] / free_weight }
  end
  return tbl
end
