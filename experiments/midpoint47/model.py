"""Two-scale, time-symmetric midpoint prediction from a pair of RGB frames."""
import torch
from torch import nn
from torch.nn import functional as F


def resize(tensor, shape):
    return F.interpolate(tensor, size=shape, mode="bilinear", align_corners=False)


def warp(image, offset):
    h, w = image.shape[-2:]
    y, x = torch.meshgrid(torch.arange(h, device=image.device), torch.arange(w, device=image.device), indexing="ij")
    coords = torch.stack((x, y)).to(image.dtype)[None] + offset
    scale = image.new_tensor([2 / w, 2 / h]).view(1, 2, 1, 1)
    grid = ((coords + .5) * scale - 1).permute(0, 2, 3, 1)
    return F.grid_sample(image, grid, mode="bilinear", padding_mode="border", align_corners=False)


def exchange(pair):
    """Exchange the two temporal halves of a [2*batch, C, H, W] tensor."""
    a, b = pair.chunk(2)
    return torch.cat((b, a))


class Stage(nn.Module):
    def __init__(self, radius, hidden):
        super().__init__()
        self.radius = radius
        kernel = 2 * radius + 1
        count = kernel ** 2
        coords = [[u, v] for v in range(-radius, radius + 1) for u in range(-radius, radius + 1)]
        self.register_buffer("offsets", torch.tensor(coords, dtype=torch.float32).T.reshape(2, count, 1, 1))
        self.embed = nn.Sequential(nn.Conv2d(3, 8, 3, padding=1), nn.LeakyReLU(.1), nn.Conv2d(8, 4, 3, padding=1))
        self.decoder = nn.Sequential(
            nn.Conv2d(count + 12, hidden, 3, padding=1), nn.LeakyReLU(.1),
            nn.Conv2d(hidden, hidden, 3, padding=1), nn.LeakyReLU(.1),
            nn.Conv2d(hidden, count + 3, 1))
        nn.init.zeros_(self.decoder[-1].weight)
        nn.init.zeros_(self.decoder[-1].bias)

    def forward(self, pair, prior):
        n, _, h, w = pair.shape
        aligned = warp(pair, prior) if prior is not None else pair
        learned = self.embed(aligned - .5)
        features = torch.cat((aligned, learned), 1)
        r = self.radius
        patches = F.unfold(F.pad(features, (r, r, r, r), mode="replicate"), 2*r+1)
        a, b = patches.reshape(n, 7, -1, h, w).chunk(2)
        # Compare samples at p + d in A and p - d in B, in raster order.
        cost = (a - b.flip(2)).abs().mean(1)
        cost = F.avg_pool2d(cost, 3, stride=1, padding=1, count_include_pad=False)
        cost = torch.cat((cost, cost.flip(1)))
        evidence = (cost.amin(1, keepdim=True) - cost) * 80
        other = exchange(aligned)
        inputs = torch.cat((evidence.clamp_min(-8), aligned, other, (aligned-other).abs(),
                            cost.amin(1, keepdim=True), aligned[:, :2]*0 if prior is None else prior/4), 1)
        decoded = self.decoder(inputs)
        prob = (evidence + decoded[:, :-3]).softmax(1)
        delta = F.conv2d(prob, self.offsets) + .75 * decoded[:, -3:-1].tanh()
        return delta if prior is None else prior + delta, decoded[:, -1:]


class Midpoint(nn.Module):
    def __init__(self):
        super().__init__()
        self.coarse = Stage(2, 24)
        self.fine = Stage(1, 16)

    def forward(self, a, b, fields=False):
        """Float RGB in [0,1]. Optional fields use pixels of their own pyramid level."""
        h, w = a.shape[-2:]
        pair = F.pad(torch.cat((a, b)), (0, -w % 8, 0, -h % 8), mode="replicate")
        quarter = F.avg_pool2d(pair, 4)
        coarse, logits = self.coarse(F.avg_pool2d(quarter, 2), None)
        flow, correction = self.fine(quarter, 2 * resize(coarse, quarter.shape[-2:]))
        logits = resize(logits, flow.shape[-2:]) + correction
        alpha = torch.sigmoid(logits - exchange(logits))
        warped = warp(pair, 4 * resize(flow, pair.shape[-2:]))
        colors = warped * resize(alpha, pair.shape[-2:])
        left, right = colors.chunk(2)
        mid = (left + right)[:, :, :h, :w]
        return (mid, coarse, flow, alpha) if fields else mid
