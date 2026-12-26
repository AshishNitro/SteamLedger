import { Navigate, Outlet, type RouteObject, ScrollRestoration } from "react-router";
import { nextStep } from "./lib/setup";
import { ColumnLayout, useColumnContext } from "./screens/ColumnLayout";
import { Columns } from "./screens/Columns";
import { Events } from "./screens/Events";
import { Import } from "./screens/Import";
import { Login } from "./screens/Login";
import { Method } from "./screens/Method";
import { NotFound, ScreenError } from "./screens/NotFound";
import { Shell } from "./screens/Shell";
import { Tags } from "./screens/Tags";

function ColumnStart() {
  return <Navigate to={nextStep(useColumnContext().setup)} replace />;
}

/** Without this, a new page would open at the scroll position of the page before it. */
function Root() {
  return (
    <>
      <Outlet />
      <ScrollRestoration />
    </>
  );
}

export const routes: RouteObject[] = [
  {
    Component: Root,
    ErrorBoundary: ScreenError,
    HydrateFallback: () => <p role="status">Loading…</p>,
    children: [
      { path: "/login", Component: Login },
      {
        path: "/",
        Component: Shell,
        children: [
          { index: true, Component: Columns },
          {
            path: "columns/:columnId",
            Component: ColumnLayout,
            children: [
              { index: true, Component: ColumnStart },
              { path: "import", Component: Import },
              { path: "tags", Component: Tags },
              { path: "events", Component: Events },
              { path: "method", Component: Method },
              { path: "quality", lazy: async () => ({ Component: (await import("./screens/Quality")).Quality }) },
              { path: "deviations", lazy: async () => ({ Component: (await import("./screens/Deviations")).Deviations }) },
              {
                path: "deviations/:deviationId",
                lazy: async () => ({ Component: (await import("./screens/Investigation")).Investigation }),
              },
            ],
          },
          { path: "*", Component: NotFound },
        ],
      },
    ],
  },
];
