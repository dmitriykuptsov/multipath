"""Optional interactive check of the exponential service time distribution."""


def main():
    import matplotlib.pyplot as plt
    import numpy as np

    if __package__:
        from .delays import ExponentialDelay
    else:
        from delays import ExponentialDelay

    samples = ExponentialDelay([0.3, 0.3]).generate(size=1000)
    plt.hist(samples, bins=30)
    plt.show()
    print(np.mean(samples))


if __name__ == "__main__":
    main()
