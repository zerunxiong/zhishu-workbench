package main

import (
	"context"
	"errors"
	"fmt"
	"log/slog"
	"net/http"
	"os"
	"os/signal"
	"syscall"

	"zhishu-relay/internal/config"
	"zhishu-relay/internal/server"
	"zhishu-relay/internal/store"
)

func main() {
	logger := slog.New(slog.NewJSONHandler(os.Stderr, &slog.HandlerOptions{
		Level: slog.LevelInfo,
	}))

	cfg, err := config.LoadFromEnv()
	if err != nil {
		fmt.Fprintf(os.Stderr, "startup configuration error: %v\n", err)
		os.Exit(2)
	}

	st, err := store.Open(store.Options{
		DataDir:         cfg.DataDir,
		MaxStorageBytes: cfg.MaxStorageBytes,
		MaxTTL:          cfg.MaxTTL,
		DefaultTTL:      cfg.DefaultTTL,
	})
	if err != nil {
		logger.Error("store_open_failed", "err", err.Error())
		os.Exit(1)
	}

	srvHandler, err := server.New(cfg, st, logger)
	if err != nil {
		logger.Error("server_init_failed", "err", err.Error())
		os.Exit(1)
	}

	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stop()

	st.StartSweeper(ctx, cfg.SweepInterval, func(removed int) {
		used, limit := st.Usage()
		logger.Info("ttl_sweep_completed",
			"removed", removed,
			"storage_used_bytes", used,
			"storage_limit_bytes", limit,
		)
	})

	httpServer := &http.Server{
		Addr:              cfg.ListenAddr,
		Handler:           srvHandler.Handler(),
		ReadHeaderTimeout: cfg.ReadHeaderTimeout,
		ReadTimeout:       cfg.ReadTimeout,
		WriteTimeout:      cfg.WriteTimeout,
		IdleTimeout:       cfg.IdleTimeout,
	}

	errCh := make(chan error, 1)
	go func() {
		logger.Info("zhishu_relay_started", "config", cfg.SafeSummary())
		if err := httpServer.ListenAndServe(); err != nil && !errors.Is(err, http.ErrServerClosed) {
			errCh <- err
		}
		close(errCh)
	}()

	select {
	case <-ctx.Done():
		logger.Info("shutdown_signal_received")
	case err := <-errCh:
		if err != nil {
			logger.Error("http_server_failed", "err", err.Error())
			stop()
			st.Wait()
			os.Exit(1)
		}
	}

	shutdownCtx, cancel := context.WithTimeout(context.Background(), cfg.ShutdownTimeout)
	defer cancel()

	if err := httpServer.Shutdown(shutdownCtx); err != nil {
		logger.Error("http_shutdown_error", "err", err.Error())
	}
	stop()
	st.Wait()
	logger.Info("zhishu_relay_stopped")
}
