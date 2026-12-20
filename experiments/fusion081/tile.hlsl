#if !defined(FX_HDR) && !defined(FX_PACK_RGB)
    // Permute complete strips of eight 16x4 groups in height.
    // Process four groups across before stepping down, i.e. 64x32 tiles.
    // Leave partial tiles on the right and bottom at their original IDs.
    uint2 group = id / uint2(16, 4);
    uint columns = size.x / 64;
    if (group.x / 4 < columns && group.y / 8 < size.y / 32) {
        uint block = (group.y % 8) * columns + group.x / 4;
        id = uint2((block / 8) * 64 + id.x % 64,
                   (group.y / 8) * 32 + (block % 8) * 4 + id.y % 4);
    }
#endif
