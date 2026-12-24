<!-- A copy of docs/fission180/my-library.md for AI models, made by tools/fission180/make_ai_docs.py: edit the original, then run the script. -->

# My Library: your own parts, in every design

**INSERT > My Library...** is one place for the parts you use again and again: the screw you downloaded once, the bracket you
drew last month. Each has a picture, a category and what is known about it. A part goes in once; after that it is a search and a
double-click away.

It is an ordinary folder on your computer. No account, no internet.

## A screw from McMaster-Carr

1. In your design: **INSERT > Insert Catalogue Part...**. Choose **McMaster-Carr**, type the part number (say `91290A228`) and
   click **Open in my web browser**.
2. On their page, choose the **3-D STEP** file and download it. The dialog in Fission 180 sees the file in your Downloads folder by
   itself.
3. **Keep in My Library** is ticked. Choose a **Category**, for example `Fasteners`, and click OK.
4. The screw is in your design and **Move** is on it: put it in its place, OK.

Next time, in any design: **INSERT > My Library...**, type `91290` or `m5 screw`, double-click the card. The supplier and the part
number are kept with it, so you can order the same one again: **Open Web Page** brings you back to its page.

MISUMI, TraceParts and any other supplier with STEP files work in the same way. Fission 180 itself downloads nothing and does not read
these websites: you download in your own browser, under the supplier's terms, and the file is yours to use on your own computer.

## Putting parts in

| What you have | What you do |
|---|---|
| A STEP or IGES file | Drop it on the My Library window, or click **Add File...** |
| A zip from a part website | The same: the parts in it are taken out |
| A component you made | Right-click it in the browser: **Add to My Library** (a body too) |
| A whole design (.FCStd) | **Add File...** |

Several files at once are fine. They go into the category that is chosen on the left (else `Other`). A file that is there already is
not added twice.

What Fission 180 does not know, it says: `Supplier: not stated`. It does not guess. **Edit...** is where you fill it in, give the part a
better name or another category. A `/` makes a category inside another: `Fasteners/Metric`.

**Electronic parts** (KiCad, EAGLE, or a zip with such files) are found by the same search and go in the same way. What is special about them:
[Bring in a part](electronics.md#bring-in-a-part).

## Finding and inserting

- Type words in any order, a size or a part number: `m5 screw`, `screw m5` and `91290a228` find the same screw.
- Fission 180's own **standard hardware** (screws, nuts, washers, bearings ...) is found by the same search. Inserting one opens
  **Hardware**, which also makes the hole.
- **Double-click** a card, or choose it and click **Insert** (Enter does it too). The part comes in at the origin as a component, and
  **Move** is on it. One Undo takes it out again.
- The same part a second time is another copy of the same component, as with Copy and Paste: the parts list counts them together.

A design keeps **its own copy** of the part. It opens on a computer without your library, and it does not change when you later change or
remove the part in the library.

## Where it is

`My Library`, inside the folder your designs are saved in. The parts are ordinary designs:

    My Library/
        Mechanical/Fasteners/M5 x 16 cap screw.FCStd

So you can open one, change it and save it: the library has the new one. In the **Data Panel**, choose **My Library** at the top to see
the folder.

**Folder > Change Folder...** chooses another place, for example a folder on a NAS that two computers share. Nothing is moved: the
parts that lie in the new folder are what you see. When the NAS is off, the parts stay listed but cannot be inserted.

**Remove** puts a part in the library's trash folder; designs that use it keep theirs.

## Not possible

- A part that is **linked** to another design (Insert Component) is refused, because it would not open without that design. Use Break Link
  on it first.
- An assembly comes in as one component with its parts inside.
- Fission 180 does not know whether a supplier changed a part since you downloaded it.
